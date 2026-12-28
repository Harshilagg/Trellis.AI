"""A target that gives prepared replies, so the right score is known before the run."""

from __future__ import annotations

from collections.abc import Mapping

from trellis_core.domain.errors import TargetError
from trellis_core.domain.results import TargetRequest, TargetResponse


class ScriptedTarget:
    """Answers each case id with the reply prepared for it."""

    def __init__(self, name: str, replies: Mapping[str, TargetResponse]) -> None:
        self._name = name
        self._replies = replies

    @property
    def name(self) -> str:
        return self._name

    async def send(self, request: TargetRequest) -> TargetResponse:
        try:
            return self._replies[request.case_id]
        except KeyError:
            raise TargetError(f"no reply prepared for {request.case_id}") from None
