"""Evals composition root: the shared engine plus the public-dataset importers."""

from __future__ import annotations

from collections.abc import Mapping

import httpx

from trellis_core.config.settings import AppConfig
from trellis_core.container import EngineContainer
from trellis_core.ports.evaluation import Clock
from trellis_core.registry import ImporterRegistry, Registry
from trellis_core.storage.jsonl_pack_repository import JsonlPackRepository
from trellis_evals.import_dataset import ImportDataset
from trellis_evals.importers import BUILTIN_IMPORTERS


class Container(EngineContainer):
    """EngineContainer with dataset importers."""

    def __init__(
        self,
        config: AppConfig,
        env: Mapping[str, str] | None = None,
        no_judge: bool = False,
        clock: Clock | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(config, env, no_judge, clock, transport)
        self.importer_registry: ImporterRegistry = Registry("dataset", BUILTIN_IMPORTERS)

    def import_dataset(self) -> ImportDataset:
        """ImportDataset wired with the built-in importers and the JSONL pack repository."""
        return ImportDataset(
            lambda name: self.importer_registry.get(name)(),
            JsonlPackRepository(),
            self.build_grader,
        )
