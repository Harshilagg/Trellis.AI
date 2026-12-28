"""Built-in dataset importers. To add one: create a module, then add ONE line below."""

from __future__ import annotations

from collections.abc import Callable

from trellis_core.ports.evaluation import DatasetImporter
from trellis_evals.importers import (
    bfcl,
    ifeval,
    prompt_injections,
    squad_v2,
    tau_bench,
    xstest,
)

BUILTIN_IMPORTERS: list[tuple[str, Callable[[], DatasetImporter]]] = [
    ("xstest", xstest.build),
    ("ifeval", ifeval.build),
    ("squad_v2", squad_v2.build),
    ("prompt_injections", prompt_injections.build),
    ("bfcl", bfcl.build),
    ("tau_bench", tau_bench.build),
]
