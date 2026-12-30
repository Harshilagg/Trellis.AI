"""Read, compare and export results."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from typing import Any, Literal

from trellis_app.domain.client_cases import JUDGE, ORIGIN, as_before_points
from trellis_app.domain.errors import Conflict, Invalid, NotFound
from trellis_app.domain.models import (
    CaseView,
    CategoryScore,
    CheckScore,
    ChosenCheck,
    Context,
    Flip,
    GradeView,
    HistoryPoint,
    JobState,
    Report,
    Results,
    Run,
    RunComparison,
    Score,
    SubjectScore,
    new_id,
)
from trellis_app.ports import ClientStore
from trellis_app.services.audit import Audit
from trellis_app.services.checks import CheckService
from trellis_core.domain.cases import TestCase
from trellis_core.domain.enums import CheckCategory, Verdict
from trellis_core.domain.reports import ReadyMadeRow, RunManifest, RunReport, RunSummary, Stats
from trellis_core.domain.results import JUDGE_ERROR_PREFIX, CaseResult, GradeResult, JudgeIdentity
from trellis_core.graders import JUDGED_CLAIMS
from trellis_core.graders.claims import NO_TEXTS
from trellis_core.graders.llm_judge import NO_JUDGE_REASON
from trellis_core.judges.claims_judge import CLAIMS_VERSION
from trellis_core.ports.evaluation import Clock, Reporter
from trellis_core.stats.categories import Check, by_category, category_stats, checks
from trellis_core.stats.comparison import flip_p_value
from trellis_core.stats.scoring import summarize_run

SIGNIFICANT = 0.05
TAGS = ("subsector", "task", "language", "difficulty", "behaviour")


def score(stats: Stats) -> Score:
    """Counts as a pass rate with its margin of error. Without any answer there is neither."""
    decided = 0 if stats.unanswered else stats.decided
    low, high = (stats.ci95 if decided else None) or (None, None)
    return Score(
        passed=stats.passed, decided=decided, failed=stats.failed, errors=stats.errors,
        skipped=stats.skipped, not_answered=stats.not_answered,
        pass_rate=stats.pass_rate if decided else None, low=low, high=high,
    )  # fmt: skip


def case_verdict(results: Sequence[CaseResult]) -> Verdict | None:
    """One verdict per case over its repeats: passed if more than half did. None = undecided."""
    decided = [r.verdict for r in results if r.verdict in (Verdict.PASSED, Verdict.FAILED)]
    if not decided:
        return None
    passes = decided.count(Verdict.PASSED)
    return Verdict.PASSED if passes * 2 > len(decided) else Verdict.FAILED


class ResultService:
    """Everything a client reads after a run."""

    def __init__(
        self,
        store: ClientStore,
        html: Reporter,
        audit: Audit,
        clock: Clock,
        ready: CheckService,
    ) -> None:
        self._store = store
        self._html = html
        self._audit = audit
        self._clock = clock
        self._ready = ready

    # ------------------------------------------------------------ one run

    def _load(
        self, ctx: Context, run_id: str
    ) -> tuple[Run, dict[str, TestCase], list[CaseResult], RunManifest]:
        run = self._store.run(ctx.workspace_id, run_id)
        cases = {c.id: c for c in self._store.run_cases(ctx.workspace_id, run_id).cases}
        manifest = self._store.manifest(ctx.workspace_id, run_id) or RunManifest(
            run_id=run.id, pack_name=run.pack_name, pack_ref=run.id, targets=run.subjects,
            repeats=run.spec.repeats, created_at=run.created_at,
        )  # fmt: skip
        return run, cases, self._store.results(ctx.workspace_id, run_id), manifest

    def _summary(self, ctx: Context, run_id: str) -> tuple[Run, RunSummary]:
        run, cases, results, manifest = self._load(ctx, run_id)
        return run, summarize_run(manifest, results, {i: c.metadata for i, c in cases.items()})

    def summary(self, ctx: Context, run_id: str) -> Results:
        """Pass rates, overall and by tag. Works while a run is going."""
        run, cases, results, manifest = self._load(ctx, run_id)
        summary = summarize_run(manifest, results, {i: c.metadata for i, c in cases.items()})
        return Results(
            run_id=run.id,
            complete=self._store.job(ctx.workspace_id, run_id).state is JobState.DONE,
            release_label=run.spec.release_label,
            subjects=[
                SubjectScore(
                    subject=t.target,
                    overall=score(t.overall),
                    by={
                        key: {value: score(s) for value, s in groups.items()}
                        for key, groups in t.by_metadata.items()
                        if key in TAGS
                    },
                    latency_p50_ms=t.latency_p50_ms,
                    **_categories(cases, [r for r in results if r.target == t.target]),
                    ready=self._ready_scores(run, [r for r in results if r.target == t.target]),
                )
                for t in summary.targets
            ],
        )

    def _ready_scores(self, run: Run, results: Sequence[CaseResult]) -> list[CheckScore]:
        """Every ready-made check of the run, also one that no case had anything for."""
        scores = []
        for chosen in run.spec.checks or []:
            found = [
                g.result
                for r in results
                if r.error is None
                for g in r.grades
                if g.check == chosen.check
            ]
            passed = sum(f.passed is True for f in found)
            failed = sum(f.passed is False for f in found)
            why = Counter(_kind_of(f.reason) for f in found if f.passed is None)
            stats = Stats(
                total=len(found), passed=passed, failed=failed,
                skipped=len(found) - passed - failed,
            )  # fmt: skip
            about = self._ready.about(chosen.check)
            scores.append(
                CheckScore(
                    check=chosen.check, name=about.name, metric=about.metric,
                    counts=chosen.counts, score=score(stats), not_checked=dict(why.most_common()),
                    ai=about.ai,
                )
            )  # fmt: skip
        return scores

    def _view(self, case: TestCase, result: CaseResult) -> CaseView:
        view = _view(case, result)
        grades = [
            g.model_copy(update={"name": self._ready.about(g.ready).name}) if g.ready else g
            for g in view.grades
        ]
        return view.model_copy(update={"grades": grades})

    def cases(self, ctx: Context, run_id: str, verdict: Verdict | None = None) -> list[CaseView]:
        """Every answer with its checks, optionally only those with one verdict."""
        _, cases, results, _ = self._load(ctx, run_id)
        return [self._view(cases[r.case_id], r) for r in results if verdict in (None, r.verdict)]

    def case(self, ctx: Context, run_id: str, case_id: str) -> list[CaseView]:
        """One case: an entry for each subject and repeat."""
        _, cases, results, _ = self._load(ctx, run_id)
        if case_id not in cases:
            raise NotFound(f"the run has no case {case_id}")
        return [self._view(cases[case_id], r) for r in results if r.case_id == case_id]

    # ------------------------------------------------------------ across runs

    def compare(
        self, ctx: Context, before: str, after: str, subject: str | None = None
    ) -> RunComparison:
        """Which cases were fixed or broken, and whether chance could explain the gap."""
        a_run, a_cases, a_results, a_made = self._load(ctx, before)
        b_run, b_cases, b_results, b_made = self._load(ctx, after)
        a_name, b_name = _pair(a_run, b_run, subject)
        a, b = _verdicts(a_results, a_name), _verdicts(b_results, b_name)
        same = [i for i in a_cases if i in b_cases and _asks(a_cases[i]) == _asks(b_cases[i])]
        both = [i for i in same if a.get(i) and b.get(i)]
        if not both:
            raise Invalid("these runs have no answered cases in common, so they can't be compared")
        left_out = len(a_cases.keys() | b_cases.keys()) - len(both)
        flips = [Flip(case_id=i, before=a[i], after=b[i]) for i in both if a[i] is not b[i]]
        fixed = [f for f in flips if f.after is Verdict.PASSED]
        broken = [f for f in flips if f.after is Verdict.FAILED]
        p = flip_p_value(len(fixed), len(broken))
        old, new = _score_of([a[i] for i in both]), _score_of([b[i] for i in both])
        points = ((new.pass_rate or 0) - (old.pass_rate or 0)) * 100
        verdict = (
            "The gap is real: chance alone would rarely give this"
            if p < SIGNIFICANT
            else "This could be chance: more cases are needed to be sure"
        )
        return RunComparison(
            before=before, after=after, subject_before=a_name, subject_after=b_name,
            cases_compared=len(both), cases_left_out=left_out,
            score_before=old, score_after=new, fixed=fixed, broken=broken, p_value=p,
            gap_is_real=p < SIGNIFICANT,
            in_words=f"{points:+.1f} points: {len(fixed)} fixed, {len(broken)} broken. "
            f"{verdict} (p = {p:.3f}).",
            graded_differently=_own_judge(a_made) != _own_judge(b_made),
            counted_differently=self._counted_differently(a_run, b_run),
        )  # fmt: skip

    def _counted_differently(self, a: Run, b: Run) -> list[str]:
        old, new = ({c.check: c for c in _counted(run)} for run in (a, b))
        changed = [i for i in {**old, **new} if old.get(i) != new.get(i)]
        return [self._ready.about(i).name for i in changed]

    def history(
        self, ctx: Context, target_id: str | None = None, model: str | None = None
    ) -> list[HistoryPoint]:
        """The scores of finished runs, oldest first."""
        if bool(target_id) == bool(model):
            raise Invalid("choose one target or one model")
        points = []
        for run in reversed(self._store.runs(ctx.workspace_id)):
            chosen = run.spec.target_id == target_id if target_id else model in run.spec.models
            if not chosen or self._store.job(ctx.workspace_id, run.id).state is not JobState.DONE:
                continue
            _, summary = self._summary(ctx, run.id)
            found = summary.for_target(model or run.subjects[0])
            if found is not None:
                points.append(
                    HistoryPoint(
                        run_id=run.id, release_label=run.spec.release_label,
                        created_at=run.created_at, pack_name=run.pack_name,
                        fingerprint=run.fingerprint, counted=_counted(run),
                        score=score(found.overall),
                    )
                )  # fmt: skip
        return points

    # ------------------------------------------------------------ reports

    def export(self, ctx: Context, run_id: str, kind: Literal["html", "json"]) -> Report:
        """Make and keep a report of a run that has stopped."""
        state = self._store.job(ctx.workspace_id, run_id).state
        if state in (JobState.QUEUED, JobState.RUNNING):
            raise Conflict("wait until the run is done, paused or cancelled")
        run, cases, results, manifest = self._load(ctx, run_id)
        if not results:
            raise Conflict("this run has no answers yet")
        method = _method(run, cases.values(), manifest, state)
        if kind == "html":
            data = {i: c.metadata for i, c in cases.items()}
            content = self._html.render(
                RunReport(
                    manifest=manifest.model_copy(update={"label": run.spec.release_label}),
                    summary=summarize_run(manifest, results, data),
                    results=results,
                    case_inputs={i: c.input_text() for i, c in cases.items()},
                    case_contexts={i: c.context for i, c in cases.items()},
                    case_metadata=data,
                    method=method,
                    checked=_checked(cases, results),
                    ready_made=self._ready_table(run, results),
                )
            ).content
        else:
            bad = (Verdict.FAILED, Verdict.ERROR)
            payload = {
                "run": run.model_dump(mode="json"),
                "results": self.summary(ctx, run_id).model_dump(mode="json"),
                "failures": [
                    self._view(cases[r.case_id], r).model_dump(mode="json")
                    for r in results
                    if r.verdict in bad
                ],
                "not_answered": [
                    {
                        "case_id": r.case_id,
                        "subject": r.target,
                        "repeat": r.repeat,
                        "error": r.error,
                    }
                    for r in results
                    if r.verdict is Verdict.NOT_ANSWERED
                ],
                "optional_missed": [
                    {
                        "case_id": r.case_id,
                        "subject": r.target,
                        "repeat": r.repeat,
                        "reason": c.reason or c.point,
                    }
                    for r in results
                    for c in _checks(cases[r.case_id], r)
                    if c.optional and c.passed is False and not c.ready
                ],
                "ready_made_failed": [
                    {
                        "case_id": r.case_id,
                        "subject": r.target,
                        "repeat": r.repeat,
                        "check": c.ready,
                        "counts": not c.optional,
                        "reason": c.reason,
                        "claims": [claim.model_dump(mode="json") for claim in c.claims],
                    }
                    for r in results
                    for c in _checks(cases[r.case_id], r)
                    if c.ready and c.passed is False
                ],
                "method": method,
            }
            content = json.dumps(payload, ensure_ascii=False, indent=2)
        report = Report(
            id=new_id("rep"), workspace_id=ctx.workspace_id, user_id=ctx.user_id,
            run_id=run_id, format=kind,
            created_at=self._clock.now(),
        )  # fmt: skip
        self._store.save_report(report, content)
        self._audit.record(ctx, "export report", run=run_id, format=kind)
        return report

    def _ready_table(self, run: Run, results: Sequence[CaseResult]) -> list[ReadyMadeRow]:
        """The ready-made checks with every subject's counts, for a report."""
        columns = {
            name: self._ready_scores(run, [r for r in results if r.target == name])
            for name in run.subjects
        }
        return [
            ReadyMadeRow(
                name=self._ready.about(chosen.check).name,
                metric=self._ready.about(chosen.check).metric,
                counts=chosen.counts,
                ai=self._ready.about(chosen.check).ai,
                not_checked={name: column[n].not_checked for name, column in columns.items()},
                by_target={
                    name: Stats(
                        total=s.passed + s.failed + s.skipped,
                        passed=s.passed,
                        failed=s.failed,
                        skipped=s.skipped,
                    )
                    for name, column in columns.items()
                    if (s := column[n].score)
                },
                failures=[
                    (r.case_id, r.target, _with_quotes(g.result))
                    for r in results
                    for g in r.grades
                    if g.check == chosen.check and g.result.passed is False
                ],
            )
            for n, chosen in enumerate(run.spec.checks or [])
        ]

    def reports(self, ctx: Context) -> list[Report]:
        """Newest first."""
        return self._store.reports(ctx.workspace_id)

    def download(self, ctx: Context, report_id: str) -> tuple[Report, str]:
        """A report and its content."""
        report, content = self._store.report(ctx.workspace_id, report_id)
        self._audit.record(ctx, "download report", report=report_id, run=report.run_id)
        return report, content


def _asks(case: TestCase) -> dict[str, Any]:
    """What makes two cases the same test. Context may differ: it belongs to the release."""
    asks = case.model_dump(mode="json", exclude={"context", "metadata", "graders"})
    # ready-made checks belong to the run, not to the question
    own = [g for g in case.graders if not g.check]
    return {**asks, "graders": as_before_points(own)}


def _counted(run: Run) -> list[ChosenCheck]:
    """The ready-made checks that can change this run's score."""
    return [c for c in run.spec.checks or [] if c.counts]


def _own_judge(manifest: RunManifest) -> JudgeIdentity | None:
    """The judge of the cases' own points. The one of ready-made checks is told by those."""
    judge = manifest.judge
    if judge is None:
        return None
    versions = [v for v in judge.prompt_version.split(", ") if v != CLAIMS_VERSION]
    return judge.model_copy(update={"prompt_version": ", ".join(versions)})


def _with_quotes(result: GradeResult) -> str:
    """Why a check failed, with the words of the answer an AI grader points at."""
    quotes = [f"“{c.evidence}”" for c in result.claims or [] if c.passed is False and c.evidence]
    return f"{result.reason}. Quoted: {' '.join(quotes)}" if quotes else result.reason


def _kind_of(reason: str) -> str:
    """Why something was not checked, without the values that make each answer different."""
    if reason.startswith(JUDGE_ERROR_PREFIX):
        return "the AI grader gave no usable reply"
    if "may or may not have gone through" in reason:
        return "calls that ended in an error could put a total over its limit"
    return reason.split(", so unclear: ")[0]


def _checks(case: TestCase, result: CaseResult) -> list[Check]:
    """A sample case's rubric asks for its facts. An old one of a client mixed several things."""
    whole = None if case.metadata.get("origin") == ORIGIN else CheckCategory.ACCURACY
    return checks(case.graders, result.grades, whole)


def _categories(cases: dict[str, TestCase], results: Sequence[CaseResult]) -> dict[str, Any]:
    """The category fields of a SubjectScore."""
    found = [_checks(cases[r.case_id], r) for r in results]
    needs: dict[CheckCategory, set[str]] = defaultdict(set)
    for its_checks in found:
        verdicts = by_category(its_checks)
        for c in its_checks:
            if c.category is None or c.passed is not None or c.optional or c.unsure:
                continue
            if verdicts[c.category] is Verdict.SKIPPED:
                if c.grader != JUDGED_CLAIMS:
                    needs[c.category].add("ai_grader" if c.grader == JUDGE else "steps")
                elif c.reason == NO_JUDGE_REASON:
                    needs[c.category].add("ai_grader")
                elif c.reason == NO_TEXTS:
                    needs[c.category].add("steps")
    return {
        "categories": [
            CategoryScore(category=category, score=score(stats), needs=sorted(needs[category]))
            for category, stats in category_stats(results, found).items()
        ],
        "not_split": sum(
            any(c.category is None and c.passed is not None for c in its) for its in found
        ),
    }


def _checked(
    cases: dict[str, TestCase], results: Sequence[CaseResult]
) -> dict[str, dict[str, Stats]]:
    """Category -> subject -> counts, for a report."""
    out: dict[str, dict[str, Stats]] = {category.value: {} for category in CheckCategory}
    for subject in dict.fromkeys(r.target for r in results):
        its = [r for r in results if r.target == subject]
        stats = category_stats(its, [_checks(cases[r.case_id], r) for r in its])
        for category, counted in stats.items():
            out[category.value][subject] = counted
    return out


def _pair(a: Run, b: Run, subject: str | None) -> tuple[str, str]:
    if subject is not None:
        if subject not in a.subjects or subject not in b.subjects:
            raise Invalid(f"{subject} is not in both runs")
        return subject, subject
    if len(a.subjects) == len(b.subjects) == 1:  # also after a rename, or two different systems
        return a.subjects[0], b.subjects[0]
    raise Invalid("these runs have several models: say which one to compare")


def _verdicts(results: Sequence[CaseResult], subject: str) -> dict[str, Verdict]:
    groups: dict[str, list[CaseResult]] = defaultdict(list)
    for r in results:
        if r.target == subject:
            groups[r.case_id].append(r)
    return {i: v for i, group in groups.items() if (v := case_verdict(group)) is not None}


def _score_of(verdicts: Sequence[Verdict]) -> Score:
    passed = sum(v is Verdict.PASSED for v in verdicts)
    return score(Stats(total=len(verdicts), passed=passed, failed=len(verdicts) - passed))


def _view(case: TestCase, r: CaseResult) -> CaseView:
    source = case.metadata.get("source")
    quotes: list[str] = []
    if isinstance(source, dict):
        quotes = source.get("quotes") or ([source["quote"]] if source.get("quote") else [])
    found = _checks(case, r)
    outcome = {True: Verdict.PASSED, False: Verdict.FAILED, None: Verdict.SKIPPED}
    return CaseView(
        case_id=r.case_id, subject=r.target, repeat=r.repeat, verdict=r.verdict,
        question=case.input_text(),
        expected_answer=str(case.metadata.get("expected_answer") or ""),
        reference=str(case.metadata.get("reference") or ""), quotes=quotes,
        answer=r.answer, error=r.error,
        grades=[
            GradeView(
                grader=c.grader, outcome=outcome[c.passed], reason=c.reason,
                optional=c.optional, category=c.category, point=c.point,
                ready=c.ready, claims=list(c.claims),
            )
            for c in found
        ],
        transcript=[{"role": m.role.value, "content": m.content} for m in r.transcript]
        if r.transcript
        else None,
        trace=r.trace.model_dump(mode="json") if r.trace else None,
        tags={k: str(case.metadata[k]) for k in TAGS if case.metadata.get(k)},
        categories=by_category(found),
    )  # fmt: skip


def _method(
    run: Run, cases: Iterable[TestCase], manifest: RunManifest, state: JobState
) -> list[str]:
    judge = (
        f"A judge model ({manifest.judge.model}, prompt {manifest.judge.prompt_version}) also "
        "checked answers. Judges make mistakes: read its reasons before acting on one case."
        if manifest.judge
        else "No judge model was used. Cases that only a judge can grade are skipped."
    )
    lines = [
        f"{run.cases} cases from: {run.pack_name}. Each was asked {run.spec.repeats} time(s).",
        "The system was tested from outside, through its own address, as a user would.",
        "Code checks compare the answer, and the agent's trace if there is one, with the case.",
        judge,
        "Pass rate = passed / (passed + failed + errors). Skipped answers are left out, and so "
        "are cases the system did not answer because it was unavailable (no connection, a "
        "timeout, or HTTP 408, 429, 502, 503 or 504). Those are listed separately.",
        "Optional points are reported, but never fail a case.",
        "Each check belongs to one category. An answer counts in a category if one of its required "
        "checks there was decided, and passes there if none of them failed.",
        "Grounding is checked against the reference passage of the case, not against what the "
        "system retrieved. Language is checked by the letters used, not by the words.",
        "The margin of error is a 95% Wilson interval: with other cases of the same kind, the "
        "pass rate would usually fall inside it.",
        f"Case set {run.fingerprint}: scores are directly comparable only within one set.",
    ]
    if run.spec.checks:
        lines.insert(
            6,
            "Ready-made checks look at every answer in the same way. They are shown beside the "
            "score, and only those marked as counting can fail a case. None of them can pass a "
            "case whose own checks could not decide.",
        )
        if any(g.check and g.type == JUDGED_CLAIMS for c in cases for g in c.graders):
            lines.insert(
                7,
                "Some ready-made checks are answered by the judge model, yes or no for each claim, "
                "with a quote that code looked up. One no fails the check. A claim without a real "
                "quote, or a part left out, makes it not checked. How often these checks are "
                "right has not been measured yet: read the quotes.",
            )
    if state is not JobState.DONE:
        lines.insert(0, f"This run is not complete ({state.value.replace('_', ' ')}).")
    return lines
