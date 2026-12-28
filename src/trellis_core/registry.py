"""Name -> factory registries, so new graders/targets/importers plug in without edits."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Generic, TypeVar

from trellis_core.domain.errors import ConfigError
from trellis_core.ports.evaluation import DatasetImporter, GraderFactory, Target

FactoryT = TypeVar("FactoryT")


class Registry(Generic[FactoryT]):
    """Maps a type name (e.g. "no_pii") to the factory that builds it."""

    def __init__(self, kind: str, entries: Iterable[tuple[str, FactoryT]] = ()) -> None:
        self._kind = kind
        self._factories: dict[str, FactoryT] = {}
        for name, factory in entries:
            self.register(name, factory)

    def register(self, name: str, factory: FactoryT) -> None:
        """Add a factory; duplicate names are a programming error."""
        if name in self._factories:
            raise ValueError(f"{self._kind} '{name}' is already registered")
        self._factories[name] = factory

    def get(self, name: str) -> FactoryT:
        """Return the factory for name, or raise ConfigError listing known names."""
        try:
            return self._factories[name]
        except KeyError:
            known = ", ".join(sorted(self._factories)) or "none"
            raise ConfigError(f"unknown {self._kind} '{name}' (known: {known})") from None

    def __contains__(self, name: object) -> bool:
        return name in self._factories

    def names(self) -> list[str]:
        """Registered names, sorted."""
        return sorted(self._factories)


GraderRegistry = Registry[GraderFactory]
TargetFactory = Callable[..., Target]
TargetRegistry = Registry[TargetFactory]
ImporterRegistry = Registry[Callable[[], DatasetImporter]]
