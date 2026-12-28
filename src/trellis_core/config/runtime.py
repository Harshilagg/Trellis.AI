"""Typed settings that come from the environment (locations only; secrets stay in env vars)."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from trellis_core.domain.cases import Frozen


class RuntimeSettings(Frozen):
    """Where Trellis keeps local data that must not live in the repo."""

    home: Path = Path.home() / ".trellis"
    firestore_credentials: Path | None = None
    offline: bool = False  # read cases from the local cache only

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> RuntimeSettings:
        """Read TRELLIS_HOME, TRELLIS_FIRESTORE_CREDENTIALS and TRELLIS_OFFLINE."""
        home = env.get("TRELLIS_HOME", "").strip()
        credentials = env.get("TRELLIS_FIRESTORE_CREDENTIALS", "").strip()
        return cls(
            home=Path(home).expanduser() if home else Path.home() / ".trellis",
            firestore_credentials=Path(credentials).expanduser() if credentials else None,
            offline=env.get("TRELLIS_OFFLINE", "").strip() in ("1", "true"),
        )
