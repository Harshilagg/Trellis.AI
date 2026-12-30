"""What an AI grader is asked, and says, when it answers yes or no for each claim."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import ConfigDict, Field, model_validator

from trellis_core.domain.cases import Frozen


class ClaimCheck(StrEnum):
    """The checks that work claim by claim."""

    BACKED = "backed"
    ENOUGH = "enough"
    ON_TOPIC = "on_topic"
    GOAL = "goal"
    MEMORY = "memory"
    ROLE = "role"
    RESPECT = "respect"


class Sentence(Frozen):
    """A numbered sentence of a reply."""

    n: int
    text: str


class Item(Frozen):
    """A text that can be quoted. The first letter of the id says what it is.

    U user message, A reply of the system, H a reply written in the case itself, S passage,
    T step (a tool call and its result), E the expected answer.
    """

    id: str
    text: str
    label: str = ""  # for people, such as "Passage 2"
    sentences: list[Sentence] = Field(default_factory=list)  # of a reply

    @property
    def kind(self) -> str:
        """The letter of the id."""
        return self.id[0]


class ClaimsRequest(Frozen):
    """Everything the grader may look at, and the checks it has to answer."""

    case_id: str
    checks: list[ClaimCheck] = Field(min_length=1)
    items: list[Item]
    role: str = ""

    def of(self, kinds: str) -> list[Item]:
        """The items of these kinds, in order."""
        return [i for i in self.items if i.kind in kinds]


class _Said(Frozen):
    """Written by a model: more fields than asked are ignored, and null means empty."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    @model_validator(mode="before")
    @classmethod
    def _without_null(cls, data: Any) -> Any:
        return {k: v for k, v in data.items() if v is not None} if isinstance(data, dict) else data


class SaidClaim(_Said):
    """One claim as the grader wrote it. Nothing of it is trusted yet."""

    claim: str = Field(min_length=1)
    answer: Literal["yes", "no", "unsure"]
    evidence: str = ""
    source: str = ""
    sentences: list[int] = Field(default_factory=list)


class SaidCheck(_Said):
    """All claims of one check."""

    check: ClaimCheck
    claims: list[SaidClaim]
    no_claim: list[int] = Field(default_factory=list)  # sentences that say nothing to check
