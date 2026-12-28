"""Loads taxonomy files, case homes and config/firestore.yaml."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from pydantic import Field, ValidationError

from trellis_core.domain.cases import Frozen
from trellis_data.domain.errors import DomainConfigError
from trellis_data.domain.tags import CaseHome, Sector, Taxonomy

BUILTIN = Path(__file__).parents[1] / "taxonomy"


def _mapping(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise DomainConfigError(f"missing file: {path}")
    data = yaml.safe_load(path.read_text("utf-8"))
    if not isinstance(data, dict):
        raise DomainConfigError(f"{path} must contain a mapping")
    return data


def load_taxonomy(folder: Path = BUILTIN) -> Taxonomy:
    """Every <sector>.yaml in the folder, checked against schema.json."""
    schema = json.loads((BUILTIN / "schema.json").read_text("utf-8"))
    sectors: dict[str, Sector] = {}
    for path in sorted(folder.glob("*.yaml")):
        data = _mapping(path)
        errors = [e.message for e in Draft202012Validator(schema).iter_errors(data)]
        if not errors and data["sector"] != path.stem:
            errors = [f"sector is {data['sector']!r} but the file is {path.name}"]
        if errors:
            raise DomainConfigError(f"{path.name}: {'; '.join(errors[:5])}")
        sectors[path.stem] = Sector.model_validate(data)
    if not sectors:
        raise DomainConfigError(f"no taxonomy files in {folder}")
    return Taxonomy(sectors=sectors)


def load_homes(path: Path) -> dict[str, CaseHome]:
    """Case id -> home, from a git-ignored YAML file."""
    try:
        return {str(k): CaseHome.model_validate(v) for k, v in _mapping(path).items()}
    except ValidationError as exc:
        raise DomainConfigError(f"{path}: {exc}") from exc


class FirestoreConfig(Frozen):
    """What the database must look like, and how much of the free tier we may use per day."""

    location: str
    edition: str
    max_reads_per_day: int = Field(gt=0, le=45_000)
    max_writes_per_day: int = Field(gt=0, le=18_000)
    max_deletes_per_day: int = Field(gt=0, le=18_000)


def load_firestore_config(path: Path) -> FirestoreConfig:
    """config/firestore.yaml. Caps above 90% of the free tier are refused."""
    try:
        return FirestoreConfig.model_validate(_mapping(path))
    except ValidationError as exc:
        raise DomainConfigError(f"{path}: {exc}") from exc
