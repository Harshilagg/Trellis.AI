"""What is left of each free model's daily budget, from the shared usage ledger."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from trellis_app.domain.models import ModelInfo, OutsideProvider
from trellis_core.guard.llm_guard import Budget
from trellis_core.guard.llm_models import LLM, LLMRole, Provider


class GuardBudgets:
    """ModelBudgets over the cost guard."""

    def __init__(self, budget: Callable[[], Budget], env: Mapping[str, str]) -> None:
        """env: where the keys are. Only whether one is there is ever told."""
        self._budget = budget
        self._env = env

    def _info(self, budget: Budget, llm: LLM) -> ModelInfo:
        left = budget.remaining(llm)
        skipped = budget.breaker.skipped(llm.provider, llm.model) is not None
        limits = [c for c in (left.cap, left.provider_cap) if c is not None]
        key = budget.models.providers[llm.provider].api_key_env
        return ModelInfo(
            name=llm.name,
            maker=llm.maker,
            provider=llm.provider,
            ready=bool(self._env.get(key, "").strip()),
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

    def judge(self, client_data: bool) -> ModelInfo | None:
        """See the port."""
        budget = self._budget()
        role = LLMRole.CLIENT_JUDGE if client_data else LLMRole.JUDGE
        judges = budget.models.by_role(role)
        return self._info(budget, judges[0]) if judges else None

    def providers(self) -> list[OutsideProvider]:
        """See the port."""
        models = self._budget().models
        used = {
            m.provider
            for role in (LLMRole.RANKED, LLMRole.JUDGE, LLMRole.CLIENT_JUDGE)
            for m in models.by_role(role)
        }
        return [_outside(name, models.providers[name]) for name in sorted(used)]


def _outside(name: str, provider: Provider) -> OutsideProvider:
    terms = provider.no_training_terms
    if terms is None:
        why = "Its free tier may keep or train on what it is sent, so it never gets your data."
        return OutsideProvider(name=name, can_be_allowed=False, terms_say=why)
    return OutsideProvider(
        name=name, can_be_allowed=True, terms_say=terms.says, terms_url=terms.url,
        checked=terms.checked,
    )  # fmt: skip
