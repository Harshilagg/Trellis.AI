"""The client's own test cases: upload, review, versions."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable
from typing import Any, Literal

from pydantic import ValidationError

from trellis_app.domain.client_cases import (
    JUDGE,
    CaseStatus,
    ClientCase,
    RowReport,
    StoredClientCase,
    UploadReport,
    categories_of,
    fingerprint,
    from_csv_row,
    graders_for,
    in_words,
    problems_in,
    to_test_case,
)
from trellis_app.domain.errors import Conflict, Invalid, NotFound
from trellis_app.domain.models import (
    OPEN_STATES,
    ChosenCheck,
    ClientPack,
    Context,
    PackVersion,
    new_id,
)
from trellis_app.ports import ClientStore
from trellis_app.services.audit import Audit
from trellis_app.services.checks import CheckService
from trellis_core.domain.cases import GraderSpec, TestCase
from trellis_core.domain.errors import TrellisError
from trellis_core.ports.evaluation import Clock, Grader

MAX_ROWS = 5000
MAX_BYTES = 10_000_000
UploadFormat = Literal["jsonl", "csv"]
PiiFinder = Callable[[str], list[str]]


class PackService:
    """Everything about client packs. Only accepted cases can run."""

    def __init__(
        self,
        store: ClientStore,
        audit: Audit,
        clock: Clock,
        build_grader: Callable[[GraderSpec], Grader],
        find_pii: PiiFinder,
        ready: CheckService,
    ) -> None:
        self._store = store
        self._audit = audit
        self._clock = clock
        self._build_grader = build_grader
        self._find_pii = find_pii
        self._ready = ready

    def all(self, ctx: Context) -> list[ClientPack]:
        """All packs."""
        return self._store.packs(ctx.workspace_id)

    def get(self, ctx: Context, pack_id: str) -> ClientPack:
        """One pack."""
        return self._store.pack(ctx.workspace_id, pack_id)

    def create(self, ctx: Context, name: str) -> ClientPack:
        """An empty pack."""
        pack = ClientPack(
            id=new_id("pack"),
            workspace_id=ctx.workspace_id,
            user_id=ctx.user_id,
            name=name,
            created_at=self._clock.now(),
        )
        self._store.save_pack(pack)
        self._audit.record(ctx, "create pack", pack=name)
        return pack

    def choose_checks(self, ctx: Context, pack_id: str, checks: list[ChosenCheck]) -> ClientPack:
        """Switch ready-made checks on or off. Runs that were started keep theirs."""
        self._ready.verify(checks)
        pack = self.get(ctx, pack_id).model_copy(update={"checks": checks})
        self._store.save_checks(pack)
        self._audit.record(
            ctx,
            "choose checks",
            pack=pack.name,
            checks=", ".join(self._ready.about(c.check).name for c in checks),
        )
        return pack

    def remove(self, ctx: Context, pack_id: str) -> None:
        """Delete a pack. Finished runs keep the cases they were started with."""
        pack = self.get(ctx, pack_id)
        for run in self._store.runs(ctx.workspace_id):
            chosen = run.spec.client_pack
            if (
                chosen is not None
                and chosen.pack_id == pack_id
                and self._store.job(ctx.workspace_id, run.id).state in OPEN_STATES
            ):
                raise Conflict("a run is using this pack; cancel it or wait until it is done")
        self._store.delete_pack(ctx.workspace_id, pack_id)
        self._audit.record(ctx, "remove pack", pack=pack.name)

    # ------------------------------------------------------------ upload

    def upload(self, ctx: Context, pack_id: str, text: str, kind: UploadFormat) -> UploadReport:
        """Save every good row as a draft, and say what is wrong with the others."""
        pack = self.get(ctx, pack_id)
        if len(text.encode()) > MAX_BYTES:
            raise Invalid("the file is larger than 10 MB; split it")
        rows = _read_csv(text) if kind == "csv" else _read_jsonl(text)
        if not rows:
            raise Invalid("the file has no cases")
        if len(rows) > MAX_ROWS:
            raise Invalid(f"at most {MAX_ROWS} cases per upload; split the file")
        before = {c.case.id: c for c in self._store.cases(ctx.workspace_id, pack_id)}
        seen: dict[str, int] = {}
        good: list[StoredClientCase] = []
        results: list[RowReport] = []
        for number, row in rows:
            report, case = self._check(number, row, seen, before)
            results.append(report)
            if case is not None and report.change != "unchanged":
                good.append(StoredClientCase(case=case))
        self._store.save_cases(ctx.workspace_id, pack_id, good)
        refused = sum(not r.ok for r in results)
        unchanged = sum(r.change == "unchanged" for r in results)
        self._audit.record(
            ctx, "upload cases", pack=pack.name, saved=str(len(good)),
            unchanged=str(unchanged), refused=str(refused),
        )  # fmt: skip
        return UploadReport(
            rows=len(rows), saved=len(good), unchanged=unchanged, refused=refused, results=results
        )

    def _check(
        self,
        number: int,
        row: dict[str, Any] | str,
        seen: dict[str, int],
        before: dict[str, StoredClientCase],
    ) -> tuple[RowReport, ClientCase | None]:
        case_id = str(row.get("id", ""))[:80] if isinstance(row, dict) else ""
        problems: list[str] = []
        case = None
        if isinstance(row, str):
            problems = [row]
        else:
            try:
                case = ClientCase.model_validate(row)
            except ValidationError as exc:
                problems = problems_in(exc)
        if case_id in seen:
            problems.append(f"the id is already used in row {seen[case_id]}")
        elif case_id:
            seen[case_id] = number
        if case is not None and not problems:
            problems = self._grader_problems(case)
        if case is None or problems:
            report = RowReport(
                row=number, case_id=case_id, ok=False, change="refused", problems=problems
            )
            return report, None
        old = before.get(case.id)
        change: Literal["new", "changed", "unchanged"] = (
            "new" if old is None else "unchanged" if old.case == case else "changed"
        )
        return self.explain(case, number, change), case

    def _grader_problems(self, case: ClientCase) -> list[str]:
        problems = []
        for spec in graders_for(case):
            try:
                self._build_grader(spec)
            except TrellisError as exc:
                problems.append(str(exc))
        return problems

    def explain(
        self, case: ClientCase, row: int = 0,
        change: Literal["new", "changed", "unchanged"] = "unchanged",
    ) -> RowReport:  # fmt: skip
        """What will be graded, and what to watch out for."""
        specs = graders_for(case)
        warnings = []
        needed = [s.type for s in specs if not s.optional]
        if set(needed) <= {JUDGE}:
            warnings.append("only the judge can grade this case: with the judge off it is skipped")
        if case.expected_tools or case.expected_sources:
            warnings.append(
                "needs a trace from the system: without one, checks on tools and sources "
                "are skipped"
            )
        if case.reference and JUDGE not in needed:
            warnings.append(
                "the reference is only shown, not checked: add expected_answer or rubric"
            )
        text = " ".join([case.question, *case.turns, case.expected_answer, case.reference])
        if kinds := self._find_pii(text):
            warnings.append(
                f"may hold personal data ({', '.join(kinds)}): use invented data in test cases"
            )
        return RowReport(
            row=row, case_id=case.id, ok=True, change=change, warnings=warnings,
            graders=[s.type for s in specs], graded_on=[in_words(s) for s in specs],
            categories=categories_of(specs),
        )  # fmt: skip

    # ------------------------------------------------------------ review

    def cases(
        self, ctx: Context, pack_id: str, status: CaseStatus | None = None
    ) -> list[StoredClientCase]:
        """The cases of a pack."""
        found = self._store.cases(ctx.workspace_id, pack_id)
        return [c for c in found if status in (None, c.status)]

    def _case(self, ctx: Context, pack_id: str, case_id: str) -> StoredClientCase:
        for case in self._store.cases(ctx.workspace_id, pack_id):
            if case.case.id == case_id:
                return case
        raise NotFound(f"the pack has no case {case_id}")

    def decide(
        self, ctx: Context, pack_id: str, status: CaseStatus, case_ids: list[str] | None = None
    ) -> int:
        """Accept or reject the named cases, or every draft. Returns how many changed."""
        pack = self.get(ctx, pack_id)
        stored = {c.case.id: c for c in self._store.cases(ctx.workspace_id, pack_id)}
        if case_ids is None:
            chosen = [c for c in stored.values() if c.status is CaseStatus.DRAFT]
        else:
            if unknown := sorted(set(case_ids) - stored.keys()):
                raise NotFound(f"the pack has no case {', '.join(unknown[:10])}")
            chosen = [stored[i] for i in dict.fromkeys(case_ids)]
        changed = [c.model_copy(update={"status": status}) for c in chosen if c.status != status]
        self._store.save_cases(ctx.workspace_id, pack_id, changed)
        self._audit.record(
            ctx, "review cases", pack=pack.name, decision=status.value, cases=str(len(changed))
        )
        return len(changed)

    def edit(self, ctx: Context, pack_id: str, case_id: str, case: ClientCase) -> StoredClientCase:
        """Replace a case. The client wrote the new text, so it counts as accepted."""
        pack = self.get(ctx, pack_id)
        self._case(ctx, pack_id, case_id)
        if case.id != case_id:
            raise Invalid("the id of a case can't change; upload it as a new case instead")
        if problems := self._grader_problems(case):
            raise Invalid("; ".join(problems))
        stored = StoredClientCase(case=case, status=CaseStatus.ACCEPTED)
        self._store.save_cases(ctx.workspace_id, pack_id, [stored])
        self._audit.record(ctx, "edit case", pack=pack.name, case=case_id)
        return stored

    # ------------------------------------------------------------ versions

    def versions(self, ctx: Context, pack_id: str) -> list[PackVersion]:
        """Oldest first."""
        return self._store.versions(ctx.workspace_id, pack_id)

    def accepted(self, ctx: Context, pack_id: str) -> list[TestCase]:
        """The accepted cases as they are now, in runnable form."""
        found = [to_test_case(c.case) for c in self.cases(ctx, pack_id, CaseStatus.ACCEPTED)]
        if not found:
            raise Invalid("this pack has no accepted cases yet: accept some first")
        return found

    def freeze(self, ctx: Context, pack_id: str) -> PackVersion:
        """A version of the accepted cases. The same cases give the same version."""
        cases = self.accepted(ctx, pack_id)
        mark = fingerprint(cases)
        versions = self.versions(ctx, pack_id)
        if versions and versions[-1].fingerprint == mark:
            return versions[-1]
        version = PackVersion(
            pack_id=pack_id, workspace_id=ctx.workspace_id, user_id=ctx.user_id,
            version=len(versions) + 1, fingerprint=mark,
            cases=len(cases), created_at=self._clock.now(),
        )  # fmt: skip
        self._store.save_version(version, cases)
        self._audit.record(
            ctx, "save pack version", pack=self.get(ctx, pack_id).name, version=str(version.version)
        )
        return version

    def version_cases(self, ctx: Context, pack_id: str, version: int) -> list[TestCase]:
        """The cases of a version."""
        return self._store.version_cases(ctx.workspace_id, pack_id, version)

    def export(self, ctx: Context, pack_id: str, version: int) -> str:
        """A version as JSONL that `trellis evals run --pack` accepts."""
        cases = self.version_cases(ctx, pack_id, version)
        self._audit.record(ctx, "export pack", pack=self.get(ctx, pack_id).name)
        return "".join(c.model_dump_json(exclude_none=True) + "\n" for c in cases)


def _read_jsonl(text: str) -> list[tuple[int, dict[str, Any] | str]]:
    """(line number, fields, or what is wrong with the line)."""
    rows: list[tuple[int, dict[str, Any] | str]] = []
    for number, line in enumerate(text.removeprefix("\ufeff").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except ValueError as exc:
            rows.append((number, f"not valid JSON: {exc}"))
            continue
        rows.append((number, value if isinstance(value, dict) else "not a JSON object"))
    return rows


def _read_csv(text: str) -> list[tuple[int, dict[str, Any] | str]]:
    """Row 1 is the header, so the first case is row 2, as in a spreadsheet."""
    rows: list[tuple[int, dict[str, Any] | str]] = []
    try:
        reader = csv.DictReader(io.StringIO(text.removeprefix("\ufeff")), strict=True)
        header = [h.strip() for h in reader.fieldnames or []]
        if "id" not in header or "question" not in header:
            raise Invalid("the first row must name the columns, with at least id and question")
        reader.fieldnames = header
        for number, row in enumerate(reader, start=2):
            if None in row:
                rows.append((number, "has more cells than the header row"))
                continue
            if not any((cell or "").strip() for cell in row.values()):
                continue
            try:
                rows.append((number, from_csv_row(row)))
            except ValueError as exc:
                rows.append((number, str(exc)))
    except csv.Error as exc:
        raise Invalid(f"the file is not valid CSV: {exc}") from exc
    return rows
