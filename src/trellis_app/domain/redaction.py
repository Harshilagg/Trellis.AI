"""Take keys and tokens out of what a client's system replied, before it is stored or shown."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from trellis_core.config.logs import REDACTED, redact
from trellis_core.domain.results import JUDGE_ERROR_PREFIX, CaseResult, GradeResult

MORE_SHAPES = re.compile(
    r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"  # AWS
    r"|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}"
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"  # Slack
    r"|\brzp_(?:live|test)_[A-Za-z0-9]{10,}"  # Razorpay
    r"|\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"  # JWT
    r"|trl_[A-Za-z0-9_-]{20,}"  # our own API tokens
)
NAMED = re.compile(
    r"(?i)(\b(?:api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|secret|password"
    r"|authorization)\b[\"']?\s*[:=]\s*[\"']?(?:bearer\s+)?)([^\s\"',;&}]{8,})"
)


def clean_text(text: str, secrets: Iterable[str] = ()) -> str:
    """Without known secrets and anything shaped or labelled like one."""
    text = MORE_SHAPES.sub(REDACTED, redact(text, secrets))
    return NAMED.sub(lambda m: m[1] + REDACTED, text)


def clean(value: Any, secrets: Iterable[str] = ()) -> Any:
    """The same for every string inside a JSON value."""
    if isinstance(value, str):
        return clean_text(value, secrets)
    if isinstance(value, dict):
        return {k: clean(v, secrets) for k, v in value.items()}
    return [clean(v, secrets) for v in value] if isinstance(value, list) else value


def redact_result(result: CaseResult, secrets: Iterable[str] = ()) -> CaseResult:
    """A result that is safe to store. Ids and verdicts stay as they are."""
    data = result.model_dump(mode="json")
    for field in ("answer", "error", "trace", "transcript"):
        data[field] = clean(data[field], secrets)
    for grade in data["grades"]:
        grade["result"]["reason"] = clean(grade["result"]["reason"], secrets)
        for point in grade["result"].get("points") or []:
            point["reason"] = clean(point["reason"], secrets)
        if claims := grade["result"].get("claims"):
            grade["result"]["claims"] = clean(claims, secrets)
    return CaseResult.model_validate(data)


def blank_answers(result: CaseResult, note: str) -> CaseResult:
    """Only the verdict: no answer, trace or reason, since a reason can quote the answer."""

    def blank(grade: GradeResult) -> GradeResult:
        points = grade.points and [p.model_copy(update={"reason": note}) for p in grade.points]
        # a verdict that never came must still be seen as missing, or the score would change
        missing = grade.reason.startswith(JUDGE_ERROR_PREFIX)
        reason = f"{JUDGE_ERROR_PREFIX}: {note}" if missing else note
        return grade.model_copy(update={"reason": reason, "points": points, "claims": None})

    grades = [g.model_copy(update={"result": blank(g.result)}) for g in result.grades]
    return result.model_copy(
        update={
            "answer": None if result.answer is None else note,
            "error": None if result.error is None else note,
            "trace": None,
            "transcript": None,
            "grades": grades,
        }
    )
