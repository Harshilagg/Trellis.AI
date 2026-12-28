"""Shared pieces for building targets from config: dependencies, settings base, secrets."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from trellis_core.domain.errors import ConfigError
from trellis_core.ports.evaluation import Target

SettingsT = TypeVar("SettingsT", bound=BaseModel)


@dataclass(frozen=True)
class TargetDeps:
    """Runtime dependencies a target factory may use (injected, never global)."""

    client: httpx.AsyncClient
    env: Mapping[str, str]


TargetBuilder = Callable[[str, Mapping[str, Any], TargetDeps], Target]
"""(target name, raw settings from config, deps) -> Target."""


class TargetSettings(BaseModel):
    """Base for each target type's settings: strict, so typos in config fail loudly."""

    model_config = ConfigDict(frozen=True, extra="forbid")


def parse_settings(model: type[SettingsT], name: str, raw: Mapping[str, Any]) -> SettingsT:
    """Validate a target's settings block, raising ConfigError with the target name."""
    try:
        return model.model_validate(dict(raw))
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        raise ConfigError(f"target '{name}': {problems}") from exc


def secret_from_env(env: Mapping[str, str], var: str | None, owner: str) -> str | None:
    """Read a secret from the environment; secrets are never stored in config files."""
    if var is None:
        return None
    value = env.get(var)
    if not value:
        raise ConfigError(f"{owner}: environment variable {var} is not set")
    return value
