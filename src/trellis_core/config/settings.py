"""Load and validate config.yaml. Secrets are referenced by env-var NAME, never stored."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from trellis_core.domain.errors import ConfigError
from trellis_core.guard.llm_models import LLM, LLMRole, ModelsFile
from trellis_core.targets.cost import Price

DEFAULT_CONFIG_PATH = Path("config.yaml")
MOCK_TARGET_NAME = "mock"
FORBIDDEN_SECRET_KEYS = frozenset({"api_key", "token", "password", "secret"})


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TargetConfig(BaseModel):
    """One target: its `type`, retry/timeout policy, and type-specific settings."""

    model_config = ConfigDict(frozen=True, extra="allow")

    type: str
    timeout_s: float = Field(default=60.0, gt=0)
    max_attempts: int = Field(default=3, ge=1)

    def settings(self) -> dict[str, Any]:
        """Type-specific settings (everything except the common fields)."""
        return dict(self.model_extra or {})

    @model_validator(mode="after")
    def _no_inline_secrets(self) -> TargetConfig:
        inline = FORBIDDEN_SECRET_KEYS & set(self.settings())
        if inline:
            raise ValueError(f"put secrets in env vars (e.g. api_key_env), not {sorted(inline)}")
        return self


class JudgeConfig(_Strict):
    """The LLM judge: an OpenAI-compatible model plus a prompt version."""

    base_url: str = "https://api.openai.com/v1"
    model: str
    api_key_env: str | None = "OPENAI_API_KEY"
    prompt_version: str = "judge_v1"
    timeout_s: float = Field(default=60.0, gt=0)
    max_attempts: int = Field(default=3, ge=1)
    json_mode: bool = True
    params: dict[str, Any] = Field(default_factory=dict)  # extra request params


class RunConfig(_Strict):
    """Run-wide defaults."""

    concurrency: int = Field(default=8, ge=1)
    output_dir: Path = Path("runs")
    cache_path: Path = Path(".trellis_cache/judge.sqlite")


class AppConfig(_Strict):
    """Whole config file. A `mock` target is always available, even with no file."""

    run: RunConfig = RunConfig()
    targets: dict[str, TargetConfig] = Field(default_factory=dict, validate_default=True)
    judge: JudgeConfig | None = None
    prices: dict[str, Price] = Field(default_factory=dict)

    @field_validator("targets")
    @classmethod
    def _ensure_mock(cls, targets: dict[str, TargetConfig]) -> dict[str, TargetConfig]:
        if MOCK_TARGET_NAME in targets:
            return targets
        return {**targets, MOCK_TARGET_NAME: TargetConfig(type="mock")}


def load_config(path: Path | None = None) -> AppConfig:
    """Load config from path (or ./config.yaml if present); defaults if neither exists."""
    chosen = path or DEFAULT_CONFIG_PATH
    if not chosen.is_file():
        if path is not None:
            raise ConfigError(f"config file not found: {path}")
        return AppConfig()
    try:
        raw = yaml.safe_load(chosen.read_text("utf-8")) or {}
        return AppConfig.model_validate(raw)
    except (yaml.YAMLError, ValidationError) as exc:
        raise ConfigError(f"{chosen}: {exc}") from exc


def apply_models_file(
    config: AppConfig, models: ModelsFile, judged_by: LLM | None = None
) -> AppConfig:
    """Targets = the models file's `ranked` models; judge = judged_by, or its `judge` model.

    Nothing else from the file can be a target, so cross-check models can't be ranked by
    accident. Retries stay low: every attempt counts against the free daily caps.
    """
    targets: dict[str, TargetConfig] = {}
    for llm in models.by_role(LLMRole.RANKED):
        provider = models.providers[llm.provider]
        targets[llm.name] = TargetConfig(
            type="openai_compatible",
            timeout_s=120.0,
            max_attempts=2,
            base_url=provider.base_url,
            model=llm.model,
            api_key_env=provider.api_key_env,
            params=dict(llm.params),
        )
    judges = [judged_by] if judged_by else models.by_role(LLMRole.JUDGE)
    judge = None
    if judges:
        llm = judges[0]
        provider = models.providers[llm.provider]
        params = dict(llm.params)
        json_mode = bool(params.pop("json_mode", False))
        judge = JudgeConfig(
            base_url=provider.base_url,
            model=llm.model,
            api_key_env=provider.api_key_env,
            timeout_s=120.0,
            max_attempts=2,
            json_mode=json_mode,
            params=params,
        )
    return config.model_copy(update={"targets": {**targets}, "judge": judge})
