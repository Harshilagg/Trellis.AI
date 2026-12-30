"""Reads the ready-made checks from `trellis_app/checks/catalogue.yaml`."""

from __future__ import annotations

from importlib.resources import files

import yaml

from trellis_app.domain.models import CheckCatalogue


def load_checks() -> CheckCatalogue:
    """The catalogue that comes with the package."""
    text = files("trellis_app").joinpath("checks/catalogue.yaml").read_text("utf-8")
    return CheckCatalogue.model_validate(yaml.safe_load(text))
