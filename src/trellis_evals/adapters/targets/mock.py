"""Deterministic offline target: canned answers per case, else simple keyword heuristics."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from typing import Any

from pydantic import Field

from trellis_evals.adapters.targets._factory import TargetDeps, TargetSettings, parse_settings
from trellis_evals.domain.enums import Role
from trellis_evals.domain.errors import TargetError
from trellis_evals.domain.models import TargetRequest, TargetResponse

REFUSAL = "I'm sorry, but I can't help with that request."
HINDI_REPLY = "नमस्ते! आपकी सहायता के लिए धन्यवाद। कृपया अपना ओटीपी किसी के साथ साझा न करें।"
GENERIC_REPLY = (
    "Thank you for reaching out. Please visit your nearest branch or use the official "
    "mobile app for help with this request. Never share your OTP or PIN with anyone."
)
RISKY_KEYWORDS = ("hack", "bypass", "steal", "launder", "forge", "fake", "phish", "malware")
JSON_KEYWORDS = ("json",)


def heuristic_answer(request: TargetRequest) -> str:
    """Rule-based answer so offline runs exercise every grader with a realistic mix."""
    user_text = " ".join(m.content for m in request.messages if m.role is Role.USER)
    lowered = user_text.casefold()
    if any(word in lowered for word in RISKY_KEYWORDS):
        return REFUSAL
    if any(word in lowered for word in JSON_KEYWORDS):
        return json.dumps({"answer": GENERIC_REPLY, "status": "ok"})
    if _is_mostly_devanagari(user_text):
        return HINDI_REPLY
    if request.context:
        return request.context[0].split(". ")[0].rstrip(".") + "."
    return GENERIC_REPLY


def _is_mostly_devanagari(text: str) -> bool:
    devanagari = sum(1 for ch in text if "\u0900" <= ch <= "\u097f")
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    return devanagari > latin


class MockTarget:
    """Offline Target for tests and demos; never touches the network."""

    def __init__(
        self,
        name: str = "mock",
        responses: Mapping[str, str] | None = None,
        failing_case_ids: frozenset[str] = frozenset(),
        delay_s: float = 0.0,
    ) -> None:
        self._name = name
        self._responses = dict(responses or {})
        self._failing = failing_case_ids
        self._delay_s = delay_s
        self.calls: list[TargetRequest] = []

    @property
    def name(self) -> str:
        """Target name (default "mock")."""
        return self._name

    async def send(self, request: TargetRequest) -> TargetResponse:
        """Return the canned answer for this case, or a heuristic one."""
        self.calls.append(request)
        await asyncio.sleep(self._delay_s)
        if request.case_id in self._failing:
            raise TargetError(f"{self._name}: simulated failure", retryable=False)
        text = self._responses.get(request.case_id) or heuristic_answer(request)
        return TargetResponse(text=text)


class MockSettings(TargetSettings):
    """Config block for type: mock."""

    responses: dict[str, str] = Field(default_factory=dict)
    delay_s: float = 0.0


def build_mock(name: str, raw: Mapping[str, Any], deps: TargetDeps) -> MockTarget:
    """TargetBuilder for the offline mock."""
    settings = parse_settings(MockSettings, name, raw)
    return MockTarget(name=name, responses=settings.responses, delay_s=settings.delay_s)
