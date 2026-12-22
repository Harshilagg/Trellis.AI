"""Shared helpers for graders: parameter parsing and text normalization."""

from __future__ import annotations

import re
from typing import TypeVar

from pydantic import BaseModel, ConfigDict, ValidationError

from trellis_evals.domain.errors import PackValidationError
from trellis_evals.domain.models import GraderSpec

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


def normalize(text: str, case_sensitive: bool) -> str:
    """Collapse whitespace and (optionally) casefold, so matching ignores formatting."""
    collapsed = _WHITESPACE.sub(" ", text).strip()
    return collapsed if case_sensitive else collapsed.casefold()
