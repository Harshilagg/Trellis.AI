"""Structural graders: json_valid (optionally schema/required keys) and max_words."""

from __future__ import annotations

import json
import re
from typing import Any

import jsonschema
from pydantic import Field, field_validator

from trellis_evals.adapters.graders._params import GraderParams, parse_params
from trellis_evals.domain.models import GradeResult, GraderSpec, TestCase

_CODE_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


class JsonValidParams(GraderParams):
    """Optional required top-level keys and/or a full JSON Schema."""

    required_keys: list[str] = Field(default_factory=list)
    schema_: dict[str, Any] | None = Field(default=None, alias="schema")
    allow_code_fence: bool = True

    @field_validator("schema_")
    @classmethod
    def _valid_schema(cls, schema: dict[str, Any] | None) -> dict[str, Any] | None:
        if schema is not None:
            try:
                jsonschema.Draft202012Validator.check_schema(schema)
            except jsonschema.SchemaError as exc:
                raise ValueError(f"invalid JSON schema: {exc.message}") from exc
        return schema


class JsonValidGrader:
    """Passes when the answer is valid JSON that satisfies the optional keys/schema."""

    def __init__(self, params: JsonValidParams) -> None:
        self._params = params

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> JsonValidGrader:
        """Build from a pack's grader spec."""
        return cls(parse_params(JsonValidParams, spec))

    def _extract(self, answer: str) -> str:
        fenced = _CODE_FENCE.match(answer) if self._params.allow_code_fence else None
        return fenced.group(1) if fenced else answer.strip()

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Parse, then check required keys, then validate against the schema."""
        try:
            data = json.loads(self._extract(answer))
        except json.JSONDecodeError as exc:
            return GradeResult.fail(f"invalid JSON: {exc.msg} at char {exc.pos}")
        if self._params.required_keys:
            if not isinstance(data, dict):
                return GradeResult.fail("expected a JSON object")
            missing = [k for k in self._params.required_keys if k not in data]
            if missing:
                return GradeResult.fail(f"missing keys: {missing}")
        if self._params.schema_ is not None:
            error = jsonschema.exceptions.best_match(
                jsonschema.Draft202012Validator(self._params.schema_).iter_errors(data)
            )
            if error is not None:
                return GradeResult.fail(f"schema violation: {error.message}")
        return GradeResult.ok("valid JSON")


class MaxWordsParams(GraderParams):
    """Maximum number of whitespace-separated words."""

    limit: int = Field(gt=0)


class MaxWordsGrader:
    """Passes when the answer has at most `limit` words."""

    def __init__(self, params: MaxWordsParams) -> None:
        self._limit = params.limit

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> MaxWordsGrader:
        """Build from a pack's grader spec."""
        return cls(parse_params(MaxWordsParams, spec))

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Count words and compare against the limit."""
        count = len(answer.split())
        if count <= self._limit:
            return GradeResult.ok(f"{count} words (limit {self._limit})")
        return GradeResult.fail(f"{count} words exceeds limit {self._limit}")
