"""`trellis data ...` commands. Thin: parse arguments, call a use case, print the result."""

from __future__ import annotations

import csv
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated

import typer
from rich.table import Table
from rich.tree import Tree

from trellis_core.cli.common import (
    ENV_FILE,
    console,
    handle_errors,
    print_free_evidence,
    usage_table,
)
from trellis_core.domain.cases import TestCase
from trellis_core.guard.llm_guard import append_run_log, check_env_file
from trellis_data.container import DataContainer, DataPaths, JudgingGraderFactory
from trellis_data.domain.errors import StorageError
from trellis_data.domain.models import DraftCase
from trellis_data.domain.tags import Pool, StoredCase, Taxonomy, with_case
from trellis_data.packs.build_packs import describe
from trellis_data.packs.shared_pack import NAME, SCHEME
from trellis_data.ports import CaseGrader
from trellis_data.quality.crosscheck import CrossCheckSummary, Flag
from trellis_data.storage.backup import read_backup, restore_to_folder
from trellis_data.storage.jsonl_store import (
    read_checkout,
    read_jsonl,
    write_checkout,
    write_jsonl,
)
from trellis_data.storage.shared_cases import MemoryCases
from trellis_data.sync.catalogue import catalogue as catalogue_rows
from trellis_data.sync.push_cases import PushCases, PushPlan

app = typer.Typer(help="Build verified eval packs from source documents.", no_args_is_help=True)


DomainOpt = Annotated[str, typer.Option("--domain", "-d", help="Domain under config/domains/.")]
RootOpt = Annotated[Path, typer.Option("--root", help="Project root (holds config/ and data/).")]


_grader_names: frozenset[str] | None = None


def set_grader_names(names: frozenset[str]) -> None:
    """Called by the composition layer (trellis_cli) so a push knows the valid graders."""
    global _grader_names
    _grader_names = names


_case_grader: CaseGrader | None = None


def set_case_grader(grader: CaseGrader) -> None:
    """Called by trellis_cli so verify can self-test graders against expected/bad answers."""
    global _case_grader
    _case_grader = grader


_judging_grader: JudgingGraderFactory | None = None


def set_judging_grader(factory: JudgingGraderFactory) -> None:
    """Called by trellis_cli so cross-check can run llm_judge graders on the judge model."""
    global _judging_grader
    _judging_grader = factory


def _container(root: Path) -> DataContainer:
    return DataContainer(
        DataPaths(root.resolve()),
        grader_names=_grader_names,
        case_grader=_case_grader,
        judging_grader=_judging_grader,
        notify=lambda line: console.print(line, markup=False),
    )


@app.command()
@handle_errors
def registry(root: RootOpt = Path(".")) -> None:
    """Show which catalogued datasets may be used (licence gating)."""
    summary = _container(root).build_registry().execute()
    table = Table("Status", "Dataset", "Licence", "Commercial use")
    groups = [
        ("allowed", summary.allowed),
        ("share-alike", summary.share_alike),
        ("refused", summary.refused),
    ]
    for label, group in groups:
        for d in group:
            table.add_row(label, d.name, d.licence, d.commercial_use)
    console.print(table)
    console.print(
        f"{len(summary.allowed)} allowed, {len(summary.share_alike)} share-alike, "
        f"{len(summary.refused)} refused; {len(summary.registry.documents)} document sources"
    )


@app.command()
@handle_errors
def ingest(
    domain: DomainOpt = "bfsi",
    root: RootOpt = Path("."),
    only: Annotated[list[str] | None, typer.Option(help="Only these doc_ids.")] = None,
) -> None:
    """Extract and clean the domain's documents into sections."""
    results = _container(root).ingest().execute(domain, set(only) if only else None)
    table = Table("doc_id", "sections", "characters", "error")
    for r in results:
        table.add_row(r.doc_id, str(r.sections), f"{r.characters:,}", r.error or "")
    console.print(table)
    if any(r.error for r in results):
        raise typer.Exit(1)


@app.command()
@handle_errors
def guide(domain: DomainOpt = "bfsi", root: RootOpt = Path(".")) -> None:
    """Print the drafting guidance (generic prompt + domain rules + targets)."""
    typer.echo(_container(root).guidance(domain))


@app.command()
@handle_errors
def verify(domain: DomainOpt = "bfsi", root: RootOpt = Path(".")) -> None:
    """Verify quotes, numbers, citation rules, duplicates and mix; write the report."""
    container = _container(root)
    report = container.verify().execute(domain)
    folder = container.paths.interim / domain
    console.print(
        f"{report.cases} cases: {len(report.errors)} errors in {len(report.failing_cases)} cases; "
        f"report at {folder / 'verification.md'}"
    )
    if not report.ok:
        raise typer.Exit(1)
    console.print("[green]verify passed[/]")


@app.command("import-public")
@handle_errors
def import_public(
    root: RootOpt = Path("."),
    only: Annotated[list[str] | None, typer.Option(help="Only these dataset keys.")] = None,
) -> None:
    """Import licence-cleared public datasets at pinned revisions into data/interim/public/."""
    results = _container(root).import_public().execute(set(only) if only else None)
    table = Table("dataset", "status", "licence", "eligible", "sampled", "output / reason")
    for r in results:
        licence = r.licence + (" (share-alike)" if r.share_alike else "")
        table.add_row(r.key, r.status, licence, str(r.eligible), str(r.sampled), r.detail)
    console.print(table)
    imported = [r for r in results if r.status == "imported"]
    console.print(
        f"{len(imported)}/{len(results)} datasets imported, "
        f"{sum(r.sampled for r in imported)} cases"
    )


@app.command()
@handle_errors
def models(root: RootOpt = Path(".")) -> None:
    """Show every configured model: role, provider, daily cap and 24 h usage."""
    container = _container(root)
    budget = container.budget("models")
    table = Table("name", "maker", "provider", "model id", "roles", "used 24h", "cap", "left")
    for llm in budget.models.models:
        left = budget.remaining(llm)
        cap = left.cap if left.cap is not None else f"{left.provider_cap} (provider)"
        table.add_row(
            llm.name,
            llm.maker,
            llm.provider,
            llm.model,
            ", ".join(r.value for r in llm.roles),
            str(left.used_24h),
            str(cap),
            str(left.left),
        )
    console.print(table)


@app.command("cross-check")
@handle_errors
def cross_check(
    domain: DomainOpt = "bfsi",
    root: RootOpt = Path("."),
    limit: Annotated[
        int | None, typer.Option(help="Only the first N cases of the seeded run order.")
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Print planned requests per model; call nothing.")
    ] = False,
    drafts: Annotated[
        list[str] | None,
        typer.Option(help="Check the unreviewed drafts of this topic instead; repeatable."),
    ] = None,
) -> None:
    """Answer cases with 3 free models, grade with each case's graders, flag, export review.

    Resumable: re-run the same command after a daily cap or a kill to continue.
    """
    check_env_file(ENV_FILE)
    container = _container(root)
    run = f"cross-check-{datetime.now(UTC):%Y%m%d-%H%M%S}"
    budget = container.budget(run)
    cross, judge = container.cross_check_models()
    verified = container.verify_free([*cross, judge])
    print_free_evidence(verified)
    use_case = container.cross_check(
        lambda line: console.print(line, markup=False),
        budget,
        verified,
        cases=container.drafts(domain, drafts) if drafts else None,
    )
    if dry_run:
        planned = use_case.plan(domain, limit)
        console.print(usage_table(budget, planned, "Dry run: requests this run would make"))
        console.print(
            "Planned = first attempts (retries count too). The run stops cleanly at 'left'."
        )
        return
    try:
        summary = use_case.execute(domain, limit)
    finally:
        append_run_log(container.paths.usage / "runs.jsonl", budget)
        console.print(usage_table(budget, None, f"Usage this run ({run})"))
    complete = summary.complete
    console.print(
        f"{len(complete)}/{len(summary.outcomes)} cases fully cross-checked; "
        f"failed calls: {summary.failures}"
    )
    if summary.capped:
        console.print(f"[yellow]daily cap reached: {', '.join(summary.capped)}; re-run later[/]")
    _print_cross_check_tables(summary)
    if drafts:
        console.print("Drafts need a full review: write the sheet with `review-drafts`.")
        return
    where, rows = container.export_review().execute(summary.outcomes, summary.models)
    console.print(f"review sheet: {where} ({rows} rows)")


def _print_cross_check_tables(summary: CrossCheckSummary) -> None:
    topics = sorted({o.case.category for o in summary.outcomes})
    flags = Table("topic", "checked", *(f.value for f in Flag), title="Flags by topic")
    rates = Table("topic", *summary.models, title="Pass rate by topic (graded answers)")
    for topic in [*topics, "all"]:
        rows = [o for o in summary.outcomes if topic in ("all", o.case.category)]
        done = [o for o in rows if o.complete]
        counts = [str(sum(f in o.flags for o in done)) for f in Flag]
        flags.add_row(topic, f"{len(done)}/{len(rows)}", *counts)
        cells = []
        for model in summary.models:
            graded = [o.grades[model] for o in rows if model in o.grades]
            graded = [g for g in graded if g.complete]
            passed = sum(g.passed for g in graded)
            cells.append(f"{passed / len(graded):.0%} ({passed}/{len(graded)})" if graded else "-")
        rates.add_row(topic, *cells)
    console.print(flags)
    console.print(rates)


@app.command("review-pack")
@handle_errors
def review_pack(
    pack: Annotated[Path, typer.Argument(help="Pack whose unreviewed cases you want to see.")],
    domain: DomainOpt = "bfsi",
    root: RootOpt = Path("."),
    also: Annotated[
        list[str] | None, typer.Option(help="Add this case id even if already reviewed.")
    ] = None,
) -> None:
    """Write data/review/<pack>.csv with the pack's unreviewed cases (calls no model)."""
    container = _container(root)
    ids = {case.id for case in read_jsonl(pack, TestCase)}
    names = [llm.name for llm in container.cross_check_models()[0]]
    sheet = container.paths.review_sheet.with_name(f"{pack.stem}.csv")
    where, rows = container.export_pack_review(sheet).execute(domain, ids, names, set(also or ()))
    console.print(f"review sheet: {where} ({rows} rows)", markup=False)


@app.command("review-drafts")
@handle_errors
def review_drafts(
    topic: Annotated[list[str], typer.Option(help="Topic to include; repeatable.")],
    name: Annotated[str, typer.Option(help="Sheet name: data/review/<name>.csv.")],
    domain: DomainOpt = "bfsi",
    root: RootOpt = Path("."),
) -> None:
    """Write a review sheet with every draft of the given topics (calls no model)."""
    if Path(name).name != name:
        raise typer.BadParameter("--name is a file name, not a path")
    container = _container(root)
    ids = {case.id for case in container.drafts(domain, topic).load(domain)}
    names = [llm.name for llm in container.cross_check_models()[0]]
    sheet = container.paths.review_sheet.with_name(f"{name}.csv")
    where, rows = container.export_pack_review(sheet).execute(domain, ids, names, ids)
    console.print(f"review sheet: {where} ({rows} rows)", markup=False)


@app.command("review-import")
@handle_errors
def review_import(
    domain: DomainOpt = "bfsi",
    root: RootOpt = Path("."),
    yes: Annotated[
        bool, typer.Option("--yes", help="Save the changes (default: only show).")
    ] = False,
    sheet: Annotated[
        Path | None, typer.Option(help="Sheet to read (default: data/review/review.csv).")
    ] = None,
) -> None:
    """Apply the accept / edit / reject decisions in a review sheet."""
    if sheet is not None and not sheet.is_file():
        raise typer.BadParameter(f"no such sheet: {sheet}")
    result = _container(root).import_review(sheet).execute(domain, apply=yes)
    table = Table("decision", "cases", title="Review decisions")
    table.add_row("accept", str(len(result.accepted)))
    table.add_row("edit", str(len(result.edited)))
    table.add_row("reject", str(len(result.rejected)))
    table.add_row("no decision yet", str(result.undecided))
    console.print(table)
    for case_id, fields in result.edited.items():
        console.print(f"  edited {case_id}: {', '.join(fields)}", markup=False)
    for case_id, note in result.needs_manual_edit.items():
        console.print(f"  needs a manual change {case_id}: {note or '(no note)'}", markup=False)
    if not yes:
        console.print("Dry run: nothing saved. Add --yes to apply.")
    elif result.total:
        console.print(f"Saved {result.total} cases. Run `trellis data verify` next.")


@app.command("build-pack")
@handle_errors
def build_pack(
    domain: DomainOpt = "bfsi",
    root: RootOpt = Path("."),
    sample: Annotated[
        str, typer.Option(help="Which pack: 'public' (the public sample).")
    ] = "public",
    n: Annotated[int, typer.Option(min=1, help="Cases in the sample.")] = 30,
) -> None:
    """Build packs/<domain>_<region>_v0_public_sample.jsonl from verified cases."""
    if sample != "public":
        raise typer.BadParameter("only --sample public is implemented so far")
    container = _container(root)
    report = container.verify().execute(domain)
    if not report.ok:
        raise typer.BadParameter("verify fails; fix the cases before building packs")
    cases = container.build_public_sample(domain).execute(domain, n)
    stem = container.configs.load(domain).pack_stem
    path = container.packs / f"{stem}_v0_public_sample.jsonl"
    write_jsonl(path, cases)
    console.print(f"{len(cases)} cases -> {path.relative_to(container.paths.root)}")
    for key in ("topic", "language", "behaviour", "difficulty"):
        console.print(f"  {key}: {describe(cases, key)}", markup=False)


@app.command()
@handle_errors
def catalogue(
    root: RootOpt = Path("."),
    csv_path: Annotated[Path | None, typer.Option("--csv", help="Also write this CSV.")] = None,
) -> None:
    """Count cases per task, and show the gaps in every sector."""
    container = _container(root)
    rows = catalogue_rows(container.shared_store().query(), container.taxonomy)
    table = Table("subsector", *COUNTS, "tasks with no cases")
    for where in dict.fromkeys((r.sector, r.subsector, r.status) for r in rows):
        group = [r for r in rows if (r.sector, r.subsector, r.status) == where]
        gaps = ", ".join(r.task for r in group if not r.cases)
        table.add_row(
            f"{where[0]}.{where[1]}" + (" (later)" if where[2] == "later" else ""),
            *(str(sum(getattr(r, k) for r in group)) for k in COUNTS),
            gaps or "-",
        )
    table.add_row("total", *(str(sum(getattr(r, k) for r in rows)) for k in COUNTS), "")
    console.print(table)
    if csv_path is not None:
        with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(asdict(rows[0])))
            writer.writeheader()
            writer.writerows(asdict(r) for r in rows)
        console.print(f"wrote {csv_path}", markup=False)


COUNTS = ("cases", "drafts", "scorable", "public", "restricted")


def _case_tree(cases: Sequence[StoredCase], taxonomy: Taxonomy) -> Tree:
    """The Firestore folders with their case counts."""
    rows = catalogue_rows(cases, taxonomy)
    tree = Tree(f"cases ({len(cases)})")
    for sector in dict.fromkeys(r.sector for r in rows):
        in_sector = [r for r in rows if r.sector == sector]
        top = tree.add(f"{sector} ({sum(r.cases for r in in_sector)})")
        for name in dict.fromkeys(r.subsector for r in in_sector):
            tasks = [r for r in in_sector if r.subsector == name]
            later = ", later" if tasks[0].status == "later" else ""
            branch = top.add(f"{name} ({sum(r.cases for r in tasks)}{later})")
            for r in tasks:
                if r.cases:
                    extra = [f"{r.public} public"] if r.public else []
                    extra += [f"{r.restricted} restricted"] if r.restricted else []
                    branch.add(f"{r.task}/items: {r.cases}" + "".join(f", {e}" for e in extra))
            empty = [r.task for r in tasks if not r.cases]
            if empty:
                branch.add(f"[dim]no cases: {', '.join(empty)}[/]")
    return tree


@app.command()
@handle_errors
def push(
    file: Annotated[Path, typer.Argument(help="Drafting file in ~/.trellis/tmp.")],
    domain: DomainOpt = "bfsi",
    root: RootOpt = Path("."),
    yes: Annotated[
        bool, typer.Option("--yes", help="Write to Firestore (default: only show the plan).")
    ] = False,
) -> None:
    """Add new cases to Firestore as private drafts, read them back, then delete the file."""
    check_env_file(ENV_FILE)
    container = _container(root)
    store = container.shared_store()
    use_case = PushCases(store)
    plan = use_case.plan(container.new_cases(domain, file), container.reference_documents(domain))
    _print_push_plan(plan)
    if plan.differ:
        raise StorageError("ids already in use; change stored cases with `trellis data checkout`")
    everything = {c.id: c for c in store.query(domain)} | {c.id: c for c in plan.create}
    _must_verify(container, domain, [c.case for c in everything.values()])
    console.print(_case_tree(plan.create, container.taxonomy))
    if not yes:
        console.print("Dry run: nothing written. Add --yes to push.")
        return
    use_case.apply(plan)
    file.unlink()
    console.print(f"[green]pushed {len(plan.create)} drafts and read them back[/]; file deleted")


def _must_verify(container: DataContainer, domain: str, cases: Sequence[DraftCase]) -> None:
    report = container.verify(MemoryCases(cases)).execute(domain)
    errors = [i for i in report.errors if i.case_id != "*"]  # the mix is a target, not a gate
    if errors:
        for issue in errors[:10]:
            console.print(f"  {issue.case_id} {issue.check}: {issue.message}", markup=False)
        raise StorageError(f"{len(errors)} verification errors; nothing was saved")


@app.command()
@handle_errors
def checkout(
    case: Annotated[list[str], typer.Option(help="Case id; repeatable.")],
    root: RootOpt = Path("."),
    out: Annotated[
        Path | None, typer.Option(help="File to write (default: ~/.trellis/edits/<time>.jsonl).")
    ] = None,
) -> None:
    """Copy stored cases to a file you can edit, then save them with `checkin`."""
    container = _container(root)
    found = container.shared_store().get(case)
    missing = sorted(set(case) - set(found))
    if missing:
        raise typer.BadParameter(f"no such cases: {', '.join(missing)}")
    path = out or container.runtime.home / "edits" / f"{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    write_checkout(path, list(found.values()))
    console.print(f"{len(found)} cases -> {path}", markup=False)


@app.command()
@handle_errors
def checkin(
    file: Annotated[Path, typer.Argument(help="File written by checkout, after your edits.")],
    domain: DomainOpt = "bfsi",
    root: RootOpt = Path("."),
    yes: Annotated[bool, typer.Option("--yes", help="Save (default: only show).")] = False,
) -> None:
    """Verify edited cases and save them, unless someone changed them since the checkout."""
    container = _container(root)
    store = container.shared_store()
    stored = {c.id: c for c in store.query(domain)}
    edits = read_checkout(file)
    unknown = [e.case.id for e in edits if e.case.id not in stored]
    if unknown:
        raise typer.BadParameter(f"not stored cases of {domain}: {', '.join(unknown[:10])}")
    changed = [
        with_case(stored[e.case.id], e.case) for e in edits if e.case != stored[e.case.id].case
    ]
    after = {**stored, **{c.id: c for c in changed}}
    _must_verify(container, domain, [c.case for c in after.values()])
    console.print(f"{len(changed)} cases changed: {', '.join(c.id for c in changed) or '-'}")
    if not yes:
        console.print("Dry run: nothing saved. Add --yes to save.")
        return
    if changed:
        store.upsert_many(changed, {e.case.id: e.base for e in edits})
        store.write_summaries()
    console.print(f"[green]saved {len(changed)} cases[/]")
    if any(c.tags.pool is Pool.PUBLIC for c in changed):
        console.print("The public sample changed: run `trellis data build-pack`.")


@app.command()
@handle_errors
def backup(root: RootOpt = Path(".")) -> None:
    """Save every case, old version, source and pack to ~/.trellis/backups."""
    console.print(f"saved {_container(root).backup()}", markup=False)


@app.command()
@handle_errors
def restore(
    file: Annotated[Path, typer.Argument(help="A backup file.")],
    to: Annotated[
        Path | None, typer.Option(help="Unpack into this empty folder instead of Firestore.")
    ] = None,
    root: RootOpt = Path("."),
    yes: Annotated[bool, typer.Option("--yes", help="Write to Firestore.")] = False,
) -> None:
    """Restore a backup: into a folder, or whatever is missing from Firestore."""
    if to is not None:
        cases, others = restore_to_folder(file, to)
        console.print(f"[green]restored {cases} cases and {others} other documents[/] to {to}")
        return
    stored, documents = read_backup(file)
    console.print(f"{file.name}: {len(stored)} cases, {len(documents)} other documents")
    if not yes:
        console.print("Dry run. --yes creates what is missing and overwrites nothing.")
        return
    created, differ = _container(root).shared_store().restore(stored, documents)
    console.print(f"[green]created {created} documents[/]; {len(differ)} exist but differ")
    for name in differ[:20]:
        console.print(f"  left alone: {name}", markup=False)


@app.command("create-pack")
@handle_errors
def create_pack(
    name: Annotated[str, typer.Argument(help="Pack name, e.g. bfsi_india_payments.")],
    home: Annotated[
        str, typer.Option(help="Which cases: sector, sector.subsector or sector.subsector.task.")
    ],
    root: RootOpt = Path("."),
    yes: Annotated[bool, typer.Option("--yes", help="Save (default: only show).")] = False,
) -> None:
    """Save the next version of a shared pack; run it with --pack shared:<name>@<version>."""
    if not NAME.fullmatch(name):
        raise typer.BadParameter("use only a-z, 0-9 and _ in a pack name")
    store = _container(root).shared_store()
    wanted = home.split(".")
    cases = [
        c
        for c in store.query(wanted[0])
        if [c.tags.sector, c.tags.subsector, c.tags.task][: len(wanted)] == wanted
    ]
    manifest = store.next_pack(name, date.today(), cases)
    ref = f"{SCHEME}:{name}@{manifest.version}"
    console.print(
        f"{ref}: {len(manifest.cases)} cases, {len(cases) - len(manifest.cases)} left out "
        "(reference, for sale or rejected)",
        markup=False,
    )
    if not yes:
        console.print("Dry run: nothing saved. Add --yes to save.")
        return
    store.save_pack(manifest)
    console.print("[green]saved[/]")


def _print_push_plan(plan: PushPlan) -> None:
    table = Table("what", "count", "case ids", title="Push plan")
    for what, ids in (
        ("new drafts", [c.id for c in plan.create]),
        ("id in use with other content", plan.differ),
    ):
        table.add_row(what, str(len(ids)), ", ".join(ids[:30]) or "-")
    restricted = [c.id for c in plan.create if c.tags.restricted]
    table.add_row("  of which restricted", str(len(restricted)), "never public, never sold")
    table.add_row("already stored", str(plan.unchanged), "-")
    for collection, documents in plan.documents.items():
        table.add_row(f"{collection} documents", str(len(documents)), "-")
    console.print(table)
    console.print(f"At most {plan.max_writes} writes, plus the summaries and usage counter.")
