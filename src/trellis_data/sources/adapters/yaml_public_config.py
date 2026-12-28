"""Loads config/public_datasets.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from trellis_data.domain.errors import DomainConfigError
from trellis_data.sources.public import PublicImportConfig


class YamlPublicConfigLoader:
    """PublicConfigLoader for one YAML file; dataset keys become spec.key."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> PublicImportConfig:
        """Parse and validate the file."""
        if not self._path.is_file():
            raise DomainConfigError(f"missing public dataset config: {self._path}")
        data: dict[str, Any] = yaml.safe_load(self._path.read_text("utf-8")) or {}
        datasets = [{"key": key, **spec} for key, spec in (data.get("datasets") or {}).items()]
        try:
            return PublicImportConfig.model_validate({**data, "datasets": datasets})
        except ValidationError as exc:
            raise DomainConfigError(f"{self._path}: {exc}") from exc
