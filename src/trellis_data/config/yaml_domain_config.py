"""Loads config/domains/<domain>/{documents.yaml, weights.yaml, rules.md}."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from trellis_data.domain.errors import DomainConfigError
from trellis_data.domain.models import DomainConfig


def _yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise DomainConfigError(f"missing domain config file: {path}")
    data = yaml.safe_load(path.read_text("utf-8")) or {}
    if not isinstance(data, dict):
        raise DomainConfigError(f"{path} must contain a mapping")
    return data


def _resolve_split(doc: dict[str, Any], presets: dict[str, Any], path: Path) -> dict[str, Any]:
    split = dict(doc.get("split") or {})
    preset_name = split.pop("preset", None)
    if preset_name is None:
        return {**doc, "split": split}
    if preset_name not in presets:
        raise DomainConfigError(
            f"{path}: {doc.get('doc_id')}: unknown split preset {preset_name!r}"
        )
    return {**doc, "split": {**presets[preset_name], **split}}


class YamlDomainConfigLoader:
    """DomainConfigLoader reading <root>/<domain>/ (root is usually config/domains)."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def available(self) -> list[str]:
        """Names of the configured domains."""
        return sorted(p.name for p in self._root.iterdir() if (p / "documents.yaml").exists())

    def load(self, domain: str) -> DomainConfig:
        """Load and validate one domain."""
        folder = self._root / domain
        if not folder.is_dir():
            raise DomainConfigError(f"unknown domain {domain!r}: no folder {folder}")
        docs_file = _yaml(folder / "documents.yaml")
        presets = docs_file.get("split_presets") or {}
        documents: list[Any] = [
            _resolve_split(d, presets, folder / "documents.yaml")
            for d in docs_file.get("documents") or []
        ]
        for owner, ids in (docs_file.get("shared_documents") or {}).items():
            owned = {d.doc_id: d for d in self.load(owner).documents}
            unknown = sorted(set(ids) - set(owned))
            if unknown:
                raise DomainConfigError(f"{folder}: {owner} has no documents {unknown}")
            documents += [owned[i].model_copy(update={"shared_from": owner}) for i in ids]
        rules_path = folder / "rules.md"
        try:
            return DomainConfig(
                name=domain,
                region=docs_file.get("region", ""),
                documents=documents,
                weights=_yaml(folder / "weights.yaml"),
                rules=rules_path.read_text("utf-8") if rules_path.exists() else "",
            )
        except ValidationError as exc:
            raise DomainConfigError(f"invalid config for domain {domain!r}: {exc}") from exc
