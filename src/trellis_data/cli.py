"""`trellis data ...` commands. Thin: parse arguments, call a use case, print the result."""

from __future__ import annotations

import csv
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, datetime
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
from trellis_data.config.yaml_taxonomy import FirestoreConfig
from trellis_data.container import DataContainer, DataPaths, JudgingGraderFactory
from trellis_data.domain.errors import StorageError
from trellis_data.domain.tags import StoredCase, Taxonomy
from trellis_data.packs.build_packs import describe
from trellis_data.ports import CaseGrader
from trellis_data.quality.crosscheck import CrossCheckSummary, Flag
from trellis_data.storage.firestore_setup import DatabaseFacts
from trellis_data.storage.jsonl_store import read_jsonl, write_jsonl
from trellis_data.sync.catalogue import catalogue as catalogue_rows
from trellis_data.sync.migrate_layout import MigrateLayout
from trellis_data.sync.push_cases import PushCases, PushPlan

app = typer.Typer(help="Build verified eval packs from source documents.", no_args_is_help=True)


DomainOpt = Annotated[str, typer.Option("--domain", "-d", help="Domain under config/domains/.")]
RootOpt = Annotated[Path, typer.Option("--root", help="Project root (holds config/ and data/).")]


_grader_names: frozenset[str] | None = None


def set_grader_names(names: frozenset[str]) -> None:
    """Called by the composition layer (trellis_cli) so draft-check knows valid graders."""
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
def draft(domain: DomainOpt = "bfsi", root: RootOpt = Path(".")) -> None:
    """Run the active drafter and write data/interim/<domain>/drafts.jsonl."""
    cases = _container(root).draft().execute(domain)
    console.print(f"{len(cases)} draft cases written for {domain}")


@app.command("draft-check")
@handle_errors
def draft_check(domain: DomainOpt = "bfsi", root: RootOpt = Path(".")) -> None:
    """Re-collect drafts with the active drafter, then check structure and grader mix."""
    container = _container(root)
    if container.draft().has_reviewed(domain):
        console.print("Cases have review decisions: checking them without re-drafting.")
    else:
        container.draft().execute(domain)
    report = container.check().execute(domain)
    share = report.judge_cases / report.cases if report.cases else 0.0
    console.print(f"{report.cases} drafts; {report.judge_cases} use llm_judge ({share:.0%})")
    for issue in report.issues:
        console.print(f"[{issue.severity}] {issue.case_id} {issue.check}: {issue.message}")
    if not report.ok:
        raise typer.Exit(1)
    console.print("[green]draft-check passed[/]")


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
        lambda line: console.print(line, markup=False), budget, verified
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
    """Build packs/<domain>_<region>_v0_public_sample.jsonl from verified drafts."""
    if sample != "public":
        raise typer.BadParameter("only --sample public is implemented so far")
    container = _container(root)
    report = container.verify().execute(domain)
    if not report.ok:
        raise typer.BadParameter("verify fails; fix the drafts before building packs")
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
    domain: DomainOpt = "bfsi",
    root: RootOpt = Path("."),
    csv_path: Annotated[Path | None, typer.Option("--csv", help="Also write this CSV.")] = None,
) -> None:
    """Count cases per task, and show the gaps in every sector."""
    container = _container(root)
    rows = catalogue_rows(container.tagged_cases(domain), container.taxonomy)
    table = Table("subsector", "cases", "scorable", "public", "restricted", "tasks with no cases")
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


COUNTS = ("cases", "scorable", "public", "restricted")


def _blocked(facts: DatabaseFacts, config: FirestoreConfig) -> bool:
    """Print what Google reports about the database; True if writing is unsafe."""
    console.print(
        f"Database: {facts.location or 'unknown region'}, {facts.edition or 'unknown edition'}"
    )
    for name in facts.unknown():
        console.print(f"[yellow]could not check: {name}[/]")
    problems = facts.problems(config)
    for problem in problems:
        console.print(f"[red]blocked:[/] {problem}")
    return bool(problems)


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


@app.command("migrate-layout")
@handle_errors
def migrate_layout(
    root: RootOpt = Path("."),
    yes: Annotated[
        bool, typer.Option("--yes", help="Copy, verify and delete (default: only show).")
    ] = False,
) -> None:
    """Move cases from cases/{case_id} into their sector/subsector/task folders."""
    check_env_file(ENV_FILE)
    container = _container(root)
    store, facts = container.shared_store()
    migration = MigrateLayout(store)
    plan = migration.plan()
    console.print(_case_tree(plan.after, container.taxonomy))
    console.print(
        f"{len(plan.flat)} cases to move, {plan.already_moved} already in their folders.\n"
        "Order: copy, read every copy back and compare, write the summaries, delete the old "
        "documents. If a copy differs, nothing is deleted."
    )
    blocked = _blocked(facts, container.firestore_config)
    if not yes:
        console.print("Dry run: nothing written. Add --yes to migrate.")
        return
    if blocked:
        raise StorageError("migration refused; fix the blocked items above first")
    migration.apply()
    console.print(f"[green]moved {len(plan.flat)} cases[/]")


@app.command()
@handle_errors
def push(
    domain: DomainOpt = "bfsi",
    root: RootOpt = Path("."),
    yes: Annotated[
        bool, typer.Option("--yes", help="Write to Firestore (default: only show the plan).")
    ] = False,
) -> None:
    """Push tagged cases to their folders in Firestore."""
    check_env_file(ENV_FILE)
    container = _container(root)
    cases = container.tagged_cases(domain)
    if not container.verify().execute(domain).ok:
        raise typer.BadParameter("verify fails; fix the cases before pushing")
    store, facts = container.shared_store()
    use_case = PushCases(store)
    plan = use_case.plan(cases, container.reference_documents(domain))
    console.print(_case_tree(cases, container.taxonomy))
    _print_push_plan(plan)
    blocked = _blocked(facts, container.firestore_config)
    if plan.old_layout:
        console.print(
            f"[red]blocked:[/] {plan.old_layout} cases are still in the old layout; "
            "run `trellis data migrate-layout` first"
        )
    if not yes:
        console.print("Dry run: nothing written. Add --yes to push.")
        return
    if blocked:
        raise StorageError("push refused; fix the blocked items above first")
    use_case.apply(plan)
    console.print(f"[green]pushed {len(plan.create) + len(plan.update)} cases[/]")


def _print_push_plan(plan: PushPlan) -> None:
    table = Table("what", "count", "case ids", title="Push plan")
    for what, cases in (("new cases", plan.create), ("changed cases", plan.update)):
        table.add_row(what, str(len(cases)), ", ".join(c.id for c in cases[:30]) or "-")
    restricted = [c.id for c in [*plan.create, *plan.update] if c.tags.restricted]
    table.add_row("  of which restricted", str(len(restricted)), "never public, never sold")
    table.add_row("unchanged cases", str(plan.unchanged), "-")
    for collection, documents in plan.documents.items():
        table.add_row(f"{collection} documents", str(len(documents)), "-")
    if plan.remote_only:
        table.add_row("only in Firestore", str(len(plan.remote_only)), "left alone")
    console.print(table)
    console.print(f"At most {plan.max_writes} writes, plus the summaries and usage counter.")
