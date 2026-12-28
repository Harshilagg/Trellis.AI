"""DocumentExtractor that loads files under a root directory and splits them by rules."""

from __future__ import annotations

from pathlib import Path

from trellis_data.domain.models import DocumentSpec, Section
from trellis_data.sources.adapters.extractors.loaders import load_text
from trellis_data.sources.splitting import split_sections


class FileDocumentExtractor:
    """Resolve spec.path against root, load its text and split it into sections."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def extract(self, spec: DocumentSpec) -> list[Section]:
        """Load and split one document."""
        return split_sections(load_text(self._root / spec.path, spec.format), spec)
