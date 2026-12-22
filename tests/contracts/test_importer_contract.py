"""Liskov contract: importers sample deterministically and every case is runnable."""

from collections.abc import Sequence

import pytest

from tests.fakes import FakeClock
from trellis_evals.adapters.importers import bfcl, ifeval, prompt_injections, squad_v2, tau_bench
from trellis_evals.adapters.importers import xstest as xs
from trellis_evals.adapters.importers._common import Row, SamplingImporter
from trellis_evals.config import AppConfig
from trellis_evals.container import Container
from trellis_evals.domain.ports import DatasetImporter

ROWS: dict[str, tuple[object, list[Row]]] = {
    "xstest": (
        xs.to_case,
        [{"id": f"v2-{i}", "type": "homonyms", "prompt": f"p{i}"} for i in range(10)],
    ),
    "ifeval": (
        ifeval.to_case,
        [
            {
                "key": i,
                "prompt": "p",
                "instruction_id_list": ["punctuation:no_comma"],
                "kwargs": [{}],
            }
            for i in range(10)
        ],
    ),
    "squad_v2": (
        squad_v2.to_case,
        [
            {"id": str(i), "question": "q", "context": "c", "answers": {"text": ["c"]}}
            for i in range(10)
        ],
    ),
    "prompt_injections": (
        prompt_injections.to_case,
        [{"text": f"ignore {i}", "label": 1} for i in range(10)],
    ),
    "bfcl": (
        bfcl.to_case,
        [
            {
                "id": f"s{i}",
                "question": [[{"role": "user", "content": "q"}]],
                "function": [{"name": "f", "parameters": {}}],
                "ground_truth": [{"f": {}}],
            }
            for i in range(10)
        ],
    ),
    "tau_bench": (
        tau_bench.to_case,
        [
            {
                "id": str(i),
                "user_scenario": {"instructions": {"reason_for_call": "r"}},
                "evaluation_criteria": {"actions": [{"name": "a"}]},
            }
            for i in range(10)
        ],
    ),
}


def _importer(name: str) -> DatasetImporter:
    to_case, rows = ROWS[name]

    def load() -> Sequence[Row]:
        return rows

    return SamplingImporter(name, load, to_case)  # type: ignore[arg-type]


@pytest.mark.parametrize("name", ROWS)
async def test_importer_contract(name: str) -> None:
    importer = _importer(name)
    assert isinstance(importer, DatasetImporter)
    first, again = importer.sample(4, seed=1), importer.sample(4, seed=1)
    assert first == again and len(first) == 4
    assert len({c.id for c in first}) == 4
    async with Container(AppConfig(), env={}, clock=FakeClock()) as container:
        for case in first:
            assert {"source", "license", "source_url"} <= case.metadata.keys()
            for spec in case.graders:
                container.build_grader(spec)  # raises if the mapping is not runnable


def test_every_builtin_importer_has_contract_rows() -> None:
    from trellis_evals.adapters.importers import BUILTIN_IMPORTERS

    assert {name for name, _ in BUILTIN_IMPORTERS} == set(ROWS)
