"""Read a trace from a client's response, and pick the case metadata a client may see."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pydantic import ValidationError

from trellis_core.domain.errors import TargetError
from trellis_core.domain.results import TargetRequest
from trellis_core.domain.traces import Trace

TRACE_KEY = "trellis_trace"


def parse_trace(raw: Any, target_name: str) -> Trace | None:
    """A Trace, or None if the response has none. A malformed one is an error, not a pass."""
    if raw is None:
        return None
    try:
        return Trace.model_validate(raw)
    except ValidationError as exc:
        where = ".".join(map(str, exc.errors()[0]["loc"]))
        raise TargetError(f"{target_name}: invalid trace at {where or 'top level'}") from exc


def chosen_metadata(request: TargetRequest, keys: Sequence[str]) -> dict[str, str]:
    """Only the keys named in config: case metadata may hold the expected answer."""
    metadata = request.metadata or {}
    return {key: metadata[key] for key in keys if key in metadata}
