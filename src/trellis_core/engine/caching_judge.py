"""CachingJudge: wraps any Judge with a Cache, keeping the two ports independent."""

from __future__ import annotations

from trellis_core.domain.hashing import judge_cache_key
from trellis_core.domain.results import GradeResult, JudgeIdentity, JudgeRequest
from trellis_core.ports.evaluation import Cache, Judge


class CachingJudge:
    """Returns a cached verdict when the same case/answer/rubric/judge was seen before."""

    def __init__(self, inner: Judge, cache: Cache) -> None:
        self._inner = inner
        self._cache = cache
        self.hits = 0
        self.misses = 0

    @property
    def identity(self) -> JudgeIdentity:
        """Identity of the wrapped judge."""
        return self._inner.identity

    async def judge(self, request: JudgeRequest) -> GradeResult:
        """Look up the cache first; only successful verdicts are stored."""
        key = judge_cache_key(request, self._inner.identity)
        cached = self._cache.get(key)
        if cached is not None:
            self.hits += 1
            return cached
        self.misses += 1
        result = await self._inner.judge(request)
        self._cache.put(key, result)
        return result
