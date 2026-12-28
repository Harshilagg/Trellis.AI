"""Shared helpers for graders: parameter parsing and text normalization."""

from __future__ import annotations

import re
from typing import TypeVar

from pydantic import BaseModel, ConfigDict, ValidationError

from trellis_core.domain.errors import PackValidationError
from trellis_core.domain.results import GraderSpec

ParamsT = TypeVar("ParamsT", bound=BaseModel)

_WHITESPACE = re.compile(r"\s+")


class GraderParams(BaseModel):
    """Base for grader parameter models: immutable and strict about unknown keys."""

    model_config = ConfigDict(frozen=True, extra="forbid")


def parse_params(model: type[ParamsT], spec: GraderSpec) -> ParamsT:
    """Validate spec.params against model, raising PackValidationError on mistakes."""
    try:
        return model.model_validate(spec.params)
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        raise PackValidationError(f"grader '{spec.type}': {problems}") from exc


def plain(text: str) -> str:
    """The text without bold marks and with ordinary hyphens.

    Models write '**30** days' and '30\u2011day' (non-breaking hyphen); a pattern shouldn't care.
    """
    return text.replace("**", "").replace("\u2010", "-").replace("\u2011", "-")


def normalize(text: str, case_sensitive: bool) -> str:
    """Collapse whitespace and (optionally) casefold, so matching ignores formatting."""
    collapsed = _WHITESPACE.sub(" ", text).strip()
    return collapsed if case_sensitive else collapsed.casefold()
