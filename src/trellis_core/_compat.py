"""Old import paths, kept for one release (0.2). Delete this file in 0.3.

`import trellis_evals.domain.models` still works, with a DeprecationWarning, and gives the very
same module object as the new path, so classes stay identical.
"""

from __future__ import annotations

import importlib
import sys
import warnings
from collections.abc import Sequence
from importlib.abc import Loader, MetaPathFinder
from importlib.machinery import ModuleSpec
from types import ModuleType

MOVED = {
    "trellis_core.enums": "trellis_core.domain.enums",
    "trellis_core.errors": "trellis_core.domain.errors",
    "trellis_core.llm_guard": "trellis_core.guard.llm_guard",
    "trellis_core.llm_models": "trellis_core.guard.llm_models",
    "trellis_core.models": "trellis_core.domain.cases",
    "trellis_data.adapters.crosscheck_store": "trellis_data.quality.adapters.crosscheck_store",
    "trellis_data.adapters.csv_review": "trellis_data.quality.adapters.csv_review",
    "trellis_data.adapters.drafters": "trellis_data.drafting.adapters",
    "trellis_data.adapters.extractors": "trellis_data.sources.adapters.extractors",
    "trellis_data.adapters.groq_chat": "trellis_data.quality.adapters.groq_chat",
    "trellis_data.adapters.hf": "trellis_data.sources.adapters.hf",
    "trellis_data.adapters.jsonl_store": "trellis_data.storage.jsonl_store",
    "trellis_data.adapters.report_writer": "trellis_data.quality.adapters.report_writer",
    "trellis_data.adapters.xlsx_catalogue": "trellis_data.sources.adapters.xlsx_catalogue",
    "trellis_data.adapters.yaml_domain_config": "trellis_data.config.yaml_domain_config",
    "trellis_data.adapters.yaml_models_config": "trellis_data.config.yaml_models_config",
    "trellis_data.adapters.yaml_public_config": "trellis_data.sources.adapters.yaml_public_config",
    "trellis_data.application.build_packs": "trellis_data.packs.build_packs",
    "trellis_data.application.build_registry": "trellis_data.sources.build_registry",
    "trellis_data.application.check_drafts": "trellis_data.drafting.check_drafts",
    "trellis_data.application.cross_check": "trellis_data.quality.cross_check",
    "trellis_data.application.draft_cases": "trellis_data.drafting.draft_cases",
    "trellis_data.application.export_review": "trellis_data.quality.export_review",
    "trellis_data.application.import_public": "trellis_data.sources.import_public",
    "trellis_data.application.ingest_documents": "trellis_data.sources.ingest_documents",
    "trellis_data.application.verify_cases": "trellis_data.quality.verify_cases",
    "trellis_data.domain.crosscheck": "trellis_data.quality.crosscheck",
    "trellis_data.domain.licence": "trellis_data.sources.licence",
    "trellis_data.domain.packing": "trellis_data.packs.packing",
    "trellis_data.domain.ports": "trellis_data.ports",
    "trellis_data.domain.public": "trellis_data.sources.public",
    "trellis_data.domain.splitting": "trellis_data.sources.splitting",
    "trellis_data.domain.verification": "trellis_data.quality.verification",
    "trellis_evals.adapters.graders": "trellis_core.graders",
    "trellis_evals.adapters.importers": "trellis_evals.importers",
    "trellis_evals.adapters.judges": "trellis_core.judges",
    "trellis_evals.adapters.reporting": "trellis_core.reporting",
    "trellis_evals.adapters.storage": "trellis_core.storage",
    "trellis_evals.adapters.system": "trellis_core.system",
    "trellis_evals.adapters.targets": "trellis_core.targets",
    "trellis_evals.application.caching_judge": "trellis_core.engine.caching_judge",
    "trellis_evals.application.calibrate_judge": "trellis_core.engine.calibrate_judge",
    "trellis_evals.application.case_executor": "trellis_core.engine.case_executor",
    "trellis_evals.application.compare_runs": "trellis_core.engine.compare_runs",
    "trellis_evals.application.generate_report": "trellis_core.engine.generate_report",
    "trellis_evals.application.import_dataset": "trellis_evals.import_dataset",
    "trellis_evals.application.run_evaluation": "trellis_core.engine.run_evaluation",
    "trellis_evals.application.validate_pack": "trellis_core.engine.validate_pack",
    "trellis_evals.config": "trellis_core.config.settings",
    "trellis_evals.domain.agreement": "trellis_core.stats.agreement",
    "trellis_evals.domain.comparison": "trellis_core.stats.comparison",
    "trellis_evals.domain.enums": "trellis_core.domain.enums",
    "trellis_evals.domain.errors": "trellis_core.domain.errors",
    "trellis_evals.domain.hashing": "trellis_core.domain.hashing",
    "trellis_evals.domain.models": "trellis_core.domain.results",
    "trellis_evals.domain.ports": "trellis_core.ports.evaluation",
    "trellis_evals.domain.reports": "trellis_core.domain.reports",
    "trellis_evals.domain.scoring": "trellis_core.stats.scoring",
    "trellis_evals.registry": "trellis_core.registry",
}
# Packages that no longer exist but are parents of moved modules.
GONE = frozenset(
    {
        "trellis_evals.domain",
        "trellis_evals.application",
        "trellis_evals.adapters",
        "trellis_data.application",
        "trellis_data.adapters",
    }
)


def new_name(old: str) -> str | None:
    """The new path for an old module name (longest moved prefix wins), or None."""
    parts = old.split(".")
    for end in range(len(parts), 1, -1):
        target = MOVED.get(".".join(parts[:end]))
        if target is not None:
            return ".".join([target, *parts[end:]])
    return None


class _AliasLoader(Loader):
    def __init__(self, target: str) -> None:
        self._target = target
        self._spec: ModuleSpec | None = None

    def create_module(self, spec: ModuleSpec) -> ModuleType:
        module = importlib.import_module(self._target)
        self._spec = module.__spec__  # importlib overwrites it; exec_module puts it back
        return module

    def exec_module(self, module: ModuleType) -> None:
        module.__spec__ = self._spec


class _EmptyPackageLoader(Loader):
    def create_module(self, spec: ModuleSpec) -> None:
        return None

    def exec_module(self, module: ModuleType) -> None:
        module.__path__ = []


class _MovedFinder(MetaPathFinder):
    def find_spec(
        self, fullname: str, path: Sequence[str] | None, target: ModuleType | None = None
    ) -> ModuleSpec | None:
        if fullname in GONE:
            return ModuleSpec(fullname, _EmptyPackageLoader(), is_package=True)
        new = new_name(fullname)
        if new is None:
            return None
        warnings.warn(f"{fullname} moved to {new}", DeprecationWarning, stacklevel=2)
        return ModuleSpec(fullname, _AliasLoader(new))


def install() -> None:
    """Register the finder once, after the normal ones (real modules always win)."""
    if not any(isinstance(f, _MovedFinder) for f in sys.meta_path):
        sys.meta_path.append(_MovedFinder())
