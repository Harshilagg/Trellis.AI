"""Runs, results, comparison and reports."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Response

from trellis_api.auth import App, Signed
from trellis_app.domain.models import (
    CaseView,
    Estimate,
    HistoryPoint,
    ModelInfo,
    Report,
    Results,
    RunComparison,
    RunSpec,
    RunView,
)
from trellis_core.domain.cases import Frozen
from trellis_core.domain.enums import Verdict

router = APIRouter(tags=["runs"])


class Models(Frozen):
    """The free models Trellis may ask, with what is left of today's limits."""

    models: list[ModelInfo]
    judge: ModelInfo | None  # for Trellis' own cases on hosted models
    client_judge: ModelInfo | None  # for every run with something of yours in it


class NewReport(Frozen):
    """Which report to make."""

    format: Literal["html", "json"] = "html"


@router.get("/models")
def models(_: Signed, app: App) -> Models:
    """Models for runs, the judge, and usage left today."""
    return Models(
        models=app.runs.models(), judge=app.runs.judge(False), client_judge=app.runs.judge()
    )


@router.get("/models/{name}/history")
def model_history(name: str, ctx: Signed, app: App) -> list[HistoryPoint]:
    """A model's scores over time."""
    return app.results.history(ctx, model=name)


@router.post("/runs/estimate")
def estimate(spec: RunSpec, ctx: Signed, app: App) -> Estimate:
    """Requests, judge calls and days a run would take. Sends nothing."""
    return app.runs.estimate(ctx, spec)


@router.post("/runs", status_code=201)
def start_run(spec: RunSpec, ctx: Signed, app: App) -> RunView:
    """Queue a run. A worker picks it up."""
    return app.runs.start(ctx, spec)


@router.get("/runs")
def list_runs(ctx: Signed, app: App) -> list[RunView]:
    """All runs, newest first."""
    return app.runs.all(ctx)


@router.get("/compare")
def compare(
    before: str, after: str, ctx: Signed, app: App, subject: str | None = None
) -> RunComparison:
    """Cases fixed and broken between two runs, and whether the gap is real."""
    return app.results.compare(ctx, before, after, subject)


@router.get("/runs/{run_id}")
def get_run(run_id: str, ctx: Signed, app: App) -> RunView:
    """State and progress."""
    return app.runs.get(ctx, run_id)


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: str, ctx: Signed, app: App) -> RunView:
    """Stop a run; its answers are kept."""
    return app.runs.cancel(ctx, run_id)


@router.post("/runs/{run_id}/resume")
def resume_run(run_id: str, ctx: Signed, app: App) -> RunView:
    """Go on with a stopped run, or retry its errors."""
    return app.runs.resume(ctx, run_id)


@router.get("/runs/{run_id}/results")
def results(run_id: str, ctx: Signed, app: App) -> Results:
    """Pass rates with margins of error, overall and by tag."""
    return app.results.summary(ctx, run_id)


@router.get("/runs/{run_id}/cases")
def run_cases(run_id: str, ctx: Signed, app: App, verdict: Verdict | None = None) -> list[CaseView]:
    """Every answer with its checks."""
    return app.results.cases(ctx, run_id, verdict)


@router.get("/runs/{run_id}/cases/{case_id}")
def run_case(run_id: str, case_id: str, ctx: Signed, app: App) -> list[CaseView]:
    """One case, for each system and repeat."""
    return app.results.case(ctx, run_id, case_id)


@router.post("/runs/{run_id}/reports", status_code=201)
def make_report(run_id: str, data: NewReport, ctx: Signed, app: App) -> Report:
    """Make an HTML or JSON report."""
    return app.results.export(ctx, run_id, data.format)


@router.get("/reports")
def list_reports(ctx: Signed, app: App) -> list[Report]:
    """All reports, newest first."""
    return app.results.reports(ctx)


@router.get("/reports/{report_id}/download")
def download_report(report_id: str, ctx: Signed, app: App) -> Response:
    """Download a report."""
    report, content = app.results.download(ctx, report_id)
    kind = "text/html" if report.format == "html" else "application/json"
    name = f'attachment; filename="trellis-{report.run_id}.{report.format}"'
    return Response(content, media_type=kind, headers={"Content-Disposition": name})
