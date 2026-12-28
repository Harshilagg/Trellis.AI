"""LLMDrafter (stub): asks a ChatModel to draft cases from sections. Not wired to any API yet.

The container only builds it when a model is explicitly configured; no paid API is used.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Sequence

from pydantic import ValidationError

from trellis_core.domain.cases import Message
from trellis_core.domain.enums import Role
from trellis_data.domain.errors import DraftError
from trellis_data.domain.models import DomainConfig, DraftCase, Section
from trellis_data.drafting.adapters.guidance import render_guidance
from trellis_data.ports import ChatModel


class LLMDrafter:
    """CaseDrafter that sends batches of sections plus guidance to a chat model."""

    def __init__(self, model: ChatModel, prompt: str, batch_size: int = 8) -> None:
        self._model = model
        self._prompt = prompt
        self._batch_size = batch_size

    def draft(self, domain: DomainConfig, sections: Sequence[Section]) -> list[DraftCase]:
        """Draft cases batch by batch; malformed lines are skipped, not trusted."""
        return asyncio.run(self._draft(domain, sections))

    async def _draft(self, domain: DomainConfig, sections: Sequence[Section]) -> list[DraftCase]:
        system = render_guidance(self._prompt, domain)
        cases: list[DraftCase] = []
        for start in range(0, len(sections), self._batch_size):
            batch = sections[start : start + self._batch_size]
            payload = "\n".join(s.model_dump_json() for s in batch)
            reply = await self._model.complete(
                [
                    Message(role=Role.SYSTEM, content=system),
                    Message(role=Role.USER, content=payload),
                ]
            )
            cases.extend(parse_cases(reply))
        if not cases:
            raise DraftError(f"{self._model.name} produced no valid cases")
        return cases


def parse_cases(reply: str) -> list[DraftCase]:
    """Parse JSON-lines model output into DraftCases, ignoring lines that do not validate."""
    cases: list[DraftCase] = []
    for line in reply.splitlines():
        line = line.strip().removeprefix("```json").removeprefix("```").strip()
        if not line.startswith("{"):
            continue
        try:
            cases.append(DraftCase.model_validate(json.loads(line)))
        except (json.JSONDecodeError, ValidationError):
            continue
    return cases
