"""Pure content hashing for cache keys."""

from __future__ import annotations

import hashlib
import json

from trellis_core.domain.results import JudgeIdentity, JudgeRequest


def judge_cache_key(request: JudgeRequest, identity: JudgeIdentity) -> str:
    """Stable hash of everything that can change a judge verdict."""
    payload = {
        "case": request.case.model_dump(mode="json", exclude={"metadata", "graders"}),
        "answer": request.answer,
        "rubric": request.rubric,
        "judge_model": identity.model,
        "prompt_version": identity.prompt_version,
    }
    if request.points:  # only then, so verdicts stored before points existed are still found
        payload["points"] = request.points
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
