"""Built-in target types. To add one: create a module, then add ONE line to BUILTIN_TARGETS."""

from __future__ import annotations

from trellis_evals.adapters.targets._factory import TargetBuilder
from trellis_evals.adapters.targets.http_app import build_http_app
from trellis_evals.adapters.targets.mock import build_mock
from trellis_evals.adapters.targets.openai_compatible import build_openai_compatible

BUILTIN_TARGETS: list[tuple[str, TargetBuilder]] = [
    ("openai_compatible", build_openai_compatible),
    ("http_app", build_http_app),
    ("mock", build_mock),
]
