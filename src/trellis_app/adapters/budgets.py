"""What is left of each free model's daily budget, from the shared usage ledger."""

from __future__ import annotations

from collections.abc import Callable

from trellis_app.domain.models import ModelInfo
from trellis_core.guard.llm_guard import Budget
from trellis_core.guard.llm_models import LLM, LLMRole


class GuardBudgets:
    """ModelBudgets over the cost guard."""

    def __init__(self, budget: Callable[[], Budget]) -> None:
        self._budget = budget

    def _info(self, budget: Budget, llm: LLM) -> ModelInfo:
        left = budget.remaining(llm)
        skipped = budget.breaker.skipped(llm.provider, llm.model) is not None
        limits = [c for c in (left.cap, left.provider_cap) if c is not None]
        return ModelInfo(
            name=llm.name,
            maker=llm.maker,
            provider=llm.provider,
            key=budget.models.providers[llm.provider].api_key_env,
            limit=min(limits),
            left=0 if skipped else left.left or 0,
            provider_limit=left.provider_cap,
            provider_left=(
                None
                if left.provider_cap is None
                else max(0, left.provider_cap - left.provider_used_24h)
            ),
        )

    def models(self) -> list[ModelInfo]:
        """See the port."""
        budget = self._budget()
        return [self._info(budget, m) for m in budget.models.by_role(LLMRole.RANKED)]

    def judge(self) -> ModelInfo | None:
        """See the port."""
        budget = self._budget()
        judges = budget.models.by_role(LLMRole.JUDGE)
        return self._info(budget, judges[0]) if judges else None
