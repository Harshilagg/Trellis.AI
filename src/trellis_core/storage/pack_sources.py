"""Loads packs from files, or from a source a product registered (e.g. `shared:name@2`)."""

from __future__ import annotations

from collections.abc import Callable

from trellis_core.domain.errors import PackValidationError, TrellisError
from trellis_core.domain.results import TestPack
from trellis_core.storage.jsonl_pack_repository import JsonlPackRepository

PackLoader = Callable[[str], TestPack]
_sources: dict[str, PackLoader] = {}


def register_pack_source(scheme: str, loader: PackLoader) -> None:
    """Load every pack reference that starts with `<scheme>:` through this loader."""
    _sources[scheme] = loader


class PackSources(JsonlPackRepository):
    """PackRepository over JSONL files and every registered source."""

    def load(self, ref: str) -> TestPack:
        """Load from the registered source, or from a file."""
        loader = _sources.get(ref.partition(":")[0]) if ":" in ref else None
        if loader is None:
            return super().load(ref)
        try:
            return loader(ref)
        except PackValidationError:
            raise
        except TrellisError as exc:
            raise PackValidationError(f"{ref}: {exc}") from exc
