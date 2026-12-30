"""Client packs and the Trellis catalogue."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from trellis_api.auth import App, Signed
from trellis_app.domain.client_cases import (
    CaseStatus,
    ClientCase,
    StoredClientCase,
    UploadReport,
)
from trellis_app.domain.errors import Invalid
from trellis_app.domain.models import (
    CatalogueRow,
    ChosenCheck,
    ClientPack,
    Name,
    PackVersion,
    ReadyChecks,
)
from trellis_app.services.packs import MAX_BYTES, UploadFormat
from trellis_core.domain.cases import Frozen

router = APIRouter(tags=["packs"])


class NewPack(Frozen):
    """The name of a pack."""

    name: Name


class Decision(Frozen):
    """Accept or reject cases. Without ids: every draft."""

    status: CaseStatus
    case_ids: list[str] | None = None


class Changed(Frozen):
    """How many cases changed."""

    changed: int


@router.get("/catalogue")
def catalogue(_: Signed, app: App) -> list[CatalogueRow]:
    """The tasks of the public sample pack, by sector and subsector."""
    return app.runs.catalogue()


@router.get("/checks")
def ready_checks(_: Signed, app: App) -> ReadyChecks:
    """The ready-made checks, and a starting set for each kind of system."""
    return app.checks.all()


@router.get("/packs")
def list_packs(ctx: Signed, app: App) -> list[ClientPack]:
    """Your packs."""
    return app.packs.all(ctx)


@router.post("/packs", status_code=201)
def create_pack(data: NewPack, ctx: Signed, app: App) -> ClientPack:
    """Create an empty pack."""
    return app.packs.create(ctx, data.name)


@router.get("/packs/{pack_id}")
def get_pack(pack_id: str, ctx: Signed, app: App) -> ClientPack:
    """One pack."""
    return app.packs.get(ctx, pack_id)


@router.put("/packs/{pack_id}/checks")
def choose_checks(pack_id: str, data: list[ChosenCheck], ctx: Signed, app: App) -> ClientPack:
    """The ready-made checks that runs of this pack start with. Replaces the earlier choice."""
    return app.packs.choose_checks(ctx, pack_id, data)


@router.delete("/packs/{pack_id}", status_code=204)
def remove_pack(pack_id: str, ctx: Signed, app: App) -> None:
    """Delete a pack and its cases."""
    app.packs.remove(ctx, pack_id)


@router.post(
    "/packs/{pack_id}/upload",
    openapi_extra={
        "requestBody": {"required": True, "content": {"text/plain": {"schema": {"type": "string"}}}}
    },
)
async def upload(
    pack_id: str, format: UploadFormat, request: Request, ctx: Signed, app: App
) -> UploadReport:
    """Upload cases as the request body (format in docs/client-case-format.md)."""
    body = bytearray()
    async for part in request.stream():
        body += part
        if len(body) > MAX_BYTES:
            raise Invalid("the file is larger than 10 MB; split it")
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise Invalid("the file is not UTF-8 text; save it again as UTF-8") from None
    return app.packs.upload(ctx, pack_id, text, format)


@router.get("/packs/{pack_id}/cases")
def list_cases(
    pack_id: str, ctx: Signed, app: App, status: CaseStatus | None = None
) -> list[StoredClientCase]:
    """The cases of a pack, optionally with one status."""
    return app.packs.cases(ctx, pack_id, status)


@router.post("/packs/{pack_id}/review")
def review(pack_id: str, data: Decision, ctx: Signed, app: App) -> Changed:
    """Accept or reject cases. Only accepted cases run."""
    return Changed(changed=app.packs.decide(ctx, pack_id, data.status, data.case_ids))


@router.put("/packs/{pack_id}/cases/{case_id}")
def edit_case(
    pack_id: str, case_id: str, data: ClientCase, ctx: Signed, app: App
) -> StoredClientCase:
    """Edit a case; it is then accepted."""
    return app.packs.edit(ctx, pack_id, case_id, data)


@router.get("/packs/{pack_id}/versions")
def versions(pack_id: str, ctx: Signed, app: App) -> list[PackVersion]:
    """Saved versions, oldest first."""
    return app.packs.versions(ctx, pack_id)


@router.post("/packs/{pack_id}/versions", status_code=201)
def save_version(pack_id: str, ctx: Signed, app: App) -> PackVersion:
    """Save the accepted cases as a version. Runs do this by themselves."""
    return app.packs.freeze(ctx, pack_id)


@router.get("/packs/{pack_id}/versions/{version}/export")
def export_version(pack_id: str, version: int, ctx: Signed, app: App) -> Response:
    """A version as JSONL, for `trellis evals run --pack`."""
    text = app.packs.export(ctx, pack_id, version)
    name = f'attachment; filename="{pack_id}-v{version}.jsonl"'
    return Response(text, media_type="application/x-ndjson", headers={"Content-Disposition": name})
