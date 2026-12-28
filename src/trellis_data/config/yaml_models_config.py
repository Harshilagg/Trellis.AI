"""Loads config/models.yaml (schema and rules live in trellis_core.guard.llm_models)."""

from __future__ import annotations

from pathlib import Path

from trellis_core.domain.errors import TrellisError
from trellis_core.guard.llm_guard import load_models_file
from trellis_core.guard.llm_models import ModelsFile
from trellis_data.domain.errors import DomainConfigError


class YamlModelsConfigLoader:
    """ModelsConfigLoader for one YAML file."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> ModelsFile:
        """Parse and validate the file."""
        try:
            return load_models_file(self._path)
        except TrellisError as exc:
            raise DomainConfigError(str(exc)) from exc
