"""config/models.yaml schema: free providers, their daily caps, and models by role.

Pure data + validation (no IO). Rules enforced here, so a bad file fails before any call:
- every provider has a daily cap; per-model caps may only lower it;
- OpenRouter-style providers can require a model-id pattern (e.g. ":free$");
- exactly 3 distinct cross-check models and 1 cross-check judge outside them;
- ranked models are never cross-check models, whichever key they run on;
- the ranking judge's maker differs from every ranked model's maker.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Any

from pydantic import Field, model_validator

from trellis_core.domain.cases import Frozen

CROSS_CHECK_SIZE = 3


class FreeCheck(StrEnum):
    """How a provider's models are confirmed to be free before any chat request."""

    LISTED = "listed"  # free-tier account; model must appear in GET /models
    OPENROUTER_PRICING = "openrouter_pricing"  # GET /models pricing must be all zero


class LLMRole(StrEnum):
    """What a model is used for."""

    CROSS_CHECK = "cross_check"
    CROSS_CHECK_JUDGE = "cross_check_judge"
    RANKED = "ranked"
    JUDGE = "judge"  # judge for ranking runs (trellis evals run)
    AGENT = "agent"  # brain of the demo agents and the security attacker


class Provider(Frozen):
    """An OpenAI-compatible endpoint used only on its free tier."""

    base_url: str = Field(min_length=1)
    api_key_env: str = Field(min_length=1)
    free_check: FreeCheck
    daily_cap_per_model: int | None = Field(default=None, gt=0)
    daily_cap_total: int | None = Field(default=None, gt=0)
    min_interval_s: float = Field(default=2.0, ge=0)
    model_pattern: str | None = None  # every model id on this provider must match
    # Stop the whole run if an error body mentions billing / credits / a paid tier. Off only
    # for providers whose ordinary rate-limit messages carry an upsell link (Groq).
    stop_on_billing_mention: bool = True

    @model_validator(mode="after")
    def _has_cap(self) -> Provider:
        if self.daily_cap_per_model is None and self.daily_cap_total is None:
            raise ValueError("set daily_cap_per_model and/or daily_cap_total")
        if self.model_pattern is not None:
            re.compile(self.model_pattern)
        return self


class LLM(Frozen):
    """One model and the roles it may play."""

    name: str = Field(min_length=1)
    maker: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    roles: list[LLMRole] = Field(min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)
    daily_cap: int | None = Field(default=None, gt=0)  # may only lower the provider's cap


class ModelsFile(Frozen):
    """The whole config/models.yaml."""

    providers: dict[str, Provider]
    models: list[LLM]

    def by_role(self, role: LLMRole) -> list[LLM]:
        """Models with the role, in file order."""
        return [m for m in self.models if role in m.roles]

    def get(self, name: str) -> LLM:
        """Model by name."""
        for model in self.models:
            if model.name == name:
                return model
        raise KeyError(name)

    def cap_for(self, model: LLM) -> int | None:
        """Effective per-model daily cap."""
        provider_cap = self.providers[model.provider].daily_cap_per_model
        caps = [c for c in (model.daily_cap, provider_cap) if c is not None]
        return min(caps) if caps else None

    @model_validator(mode="after")
    def _rules(self) -> ModelsFile:
        names = [m.name for m in self.models]
        if len(set(names)) != len(names):
            raise ValueError("model names must be unique")
        for m in self.models:
            provider = self.providers.get(m.provider)
            if provider is None:
                raise ValueError(f"{m.name}: unknown provider {m.provider!r}")
            if provider.model_pattern and not re.search(provider.model_pattern, m.model):
                raise ValueError(
                    f"{m.name}: model id {m.model!r} must match {provider.model_pattern!r} "
                    f"on {m.provider}"
                )
            cap = provider.daily_cap_per_model
            if m.daily_cap is not None and cap is not None and m.daily_cap > cap:
                raise ValueError(f"{m.name}: daily_cap {m.daily_cap} exceeds provider cap {cap}")
        self._check_roles()
        return self

    def _check_roles(self) -> None:
        cross = self.by_role(LLMRole.CROSS_CHECK)
        cross_ids = {m.model for m in cross}
        if cross and len(cross_ids) != CROSS_CHECK_SIZE:
            raise ValueError(f"need exactly {CROSS_CHECK_SIZE} distinct cross_check models")
        cc_judges = self.by_role(LLMRole.CROSS_CHECK_JUDGE)
        if cross and len(cc_judges) != 1:
            raise ValueError("need exactly one cross_check_judge")
        if any(j.model in cross_ids for j in cc_judges):
            raise ValueError("the cross_check_judge must not be a cross_check model")
        ranked = self.by_role(LLMRole.RANKED)
        reused = [m.name for m in ranked if m.model in cross_ids]
        if reused:
            raise ValueError(f"ranked models must not be cross_check models: {reused}")
        judges = self.by_role(LLMRole.JUDGE)
        if len(judges) > 1:
            raise ValueError("at most one ranking judge")
        if judges and ranked:
            judge = judges[0]
            if judge.name in {m.name for m in ranked}:
                raise ValueError("the ranking judge must not be ranked")
            makers = {m.maker.lower() for m in ranked}
            if judge.maker.lower() in makers:
                raise ValueError(
                    f"the ranking judge ({judge.maker}) must be from a different maker than "
                    f"every ranked model"
                )
