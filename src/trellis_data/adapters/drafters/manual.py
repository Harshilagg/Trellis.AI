"""ManualDrafter: cases written by hand into <interim>/<domain>/manual/*.jsonl."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from trellis_data.adapters.jsonl_store import read_jsonl
from trellis_data.domain.errors import DraftError
from trellis_data.domain.models import DomainConfig, DraftCase, Section


class ManualDrafter:
    """CaseDrafter that reads hand-written batches (one file per topic, any names)."""

    def __init__(self, interim: Path) -> None:
        self._interim = interim

    def manual_dir(self, domain: str) -> Path:
        """Where hand-written batches live for a domain."""
        return self._interim / domain / "manual"

    def draft(self, domain: DomainConfig, sections: Sequence[Section]) -> list[DraftCase]:
        """Return every hand-written case, rejecting duplicate ids."""
        folder = self.manual_dir(domain.name)
        files = sorted(folder.glob("*.jsonl")) if folder.is_dir() else []
        if not files:
            raise DraftError(f"no hand-written batches in {folder}")
        cases = [case for path in files for case in read_jsonl(path, DraftCase)]
        ids = [c.id for c in cases]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise DraftError(f"duplicate case ids: {dupes[:10]}")
        return cases
