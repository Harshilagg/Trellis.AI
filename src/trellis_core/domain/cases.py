"""Shared immutable types used by every Trellis package: test cases, packs, provenance."""

from __future__ import annotations

from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
)

from trellis_core.domain.enums import Category, CheckCategory, Role


class Frozen(BaseModel):
    """Base for immutable, strictly-validated domain models."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Message(Frozen):
    """One chat message sent to a target."""

    role: Role
    content: str


class ToolSpec(Frozen):
    """A tool the target may call (agent testing); JSON-schema parameters."""

    name: str
    description: str = ""
    parameters: dict[str, Any] = Field(default_factory=dict)


class GraderSpec(Frozen):
    """Declares which grader to apply to a case and with which parameters.

    An optional grader is run and reported, but its result never fails the case.
    """

    type: str = Field(min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)
    optional: bool = False
    category: CheckCategory | None = None  # None = the usual one (stats/categories.py)
    check: str = ""  # the ready-made check this comes from, if the case didn't ask for it

    @model_serializer(mode="wrap")
    def _omit_default(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """Write these only when set, so other graders keep their hashes."""
        data: dict[str, Any] = handler(self)
        if not self.optional:
            data.pop("optional", None)
        if self.category is None:
            data.pop("category", None)
        if not self.check:
            data.pop("check", None)
        return data


class TestCase(Frozen):
    """A single input to send to a target, plus how to grade its answer."""

    __test__ = False  # stop pytest from collecting this class

    id: str = Field(min_length=1)
    category: Category
    input: str | list[Message]
    follow_ups: list[str] = Field(default_factory=list)  # said one by one, after each answer
    system: str | None = None
    context: list[str] = Field(default_factory=list)
    tools: list[ToolSpec] | None = None
    graders: list[GraderSpec] = Field(min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_serializer(mode="wrap")
    def _omit_default(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """Write `follow_ups` only when set, so hashes of single-turn cases stay the same."""
        data: dict[str, Any] = handler(self)
        if not self.follow_ups:
            data.pop("follow_ups", None)
        return data

    @property
    def turns(self) -> int:
        """Requests one run of this case takes."""
        return 1 + len(self.follow_ups)

    def messages(self) -> list[Message]:
        """Return the full chat transcript (system + user turns) for this case."""
        turns: list[Message] = []
        if self.system:
            turns.append(Message(role=Role.SYSTEM, content=self.system))
        if isinstance(self.input, str):
            turns.append(Message(role=Role.USER, content=self.input))
        else:
            turns.extend(self.input)
        return turns

    def input_text(self) -> str:
        """Return the input as plain text, for reports and judge prompts."""
        if isinstance(self.input, str) and not self.follow_ups:
            return self.input
        said = [Message(role=Role.USER, content=t) for t in self.follow_ups]
        first = self.messages()[1 if self.system else 0 :]
        return "\n".join(f"{m.role}: {m.content}" for m in [*first, *said])


class TestPack(Frozen):
    """A named, ordered collection of test cases with unique ids."""

    __test__ = False

    name: str
    cases: list[TestCase]

    @field_validator("cases")
    @classmethod
    def _unique_ids(cls, cases: list[TestCase]) -> list[TestCase]:
        seen: set[str] = set()
        duplicates: set[str] = set()
        for case in cases:
            if case.id in seen:
                duplicates.add(case.id)
            seen.add(case.id)
        if duplicates:
            raise ValueError(f"duplicate case ids: {sorted(duplicates)}")
        return cases


class Provenance(Frozen):
    """Where a case came from and under which licence it may be redistributed."""

    source: str = Field(min_length=1)
    source_id: str = ""
    source_url: str = ""
    revision: str = ""
    licence: str = Field(min_length=1)
    attribution: str = ""
    share_alike: bool = False

    def as_metadata(self) -> dict[str, Any]:
        """Flatten into TestCase.metadata keys (non-empty fields only)."""
        return {k: v for k, v in self.model_dump().items() if v not in ("", None)}
