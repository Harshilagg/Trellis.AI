"""Pure content hashing for cache keys."""

from __future__ import annotations

import hashlib
import json

from trellis_evals.domain.models import JudgeIdentity, JudgeRequest


def judge_cache_key(request: JudgeRequest, identity: JudgeIdentity) -> str:
    """Stable hash of everything that can change a judge verdict."""
    payload = {
        "case": request.case.model_dump(mode="json", exclude={"metadata", "graders"}),
        "answer": request.answer,
        "rubric": request.rubric,
        "judge_model": identity.model,
        "prompt_version": identity.prompt_version,
    }
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
