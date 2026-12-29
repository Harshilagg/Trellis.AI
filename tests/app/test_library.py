"""The only Trellis cases the app can reach are the public sample ones."""

import json
from pathlib import Path

import pytest

from trellis_api.library import SAMPLE, SampleLibrary
from trellis_app.domain.errors import Invalid, Unavailable
from trellis_app.domain.models import TrellisChoice
from trellis_core.graders import BUILTIN_GRADERS

PACKS = Path(__file__).parents[2] / "packs"
ALL = [TrellisChoice(sector="bfsi")]


def test_the_whole_library_is_the_public_sample() -> None:
    public = [json.loads(x)["id"] for x in (PACKS / f"{SAMPLE}.jsonl").read_text().splitlines()]
    library = SampleLibrary(PACKS)
    assert [c.id for c in library.choose(ALL)] == public
    assert sum(r.cases for r in library.catalogue()) == len(public) == 30
    assert all(r.cases for r in library.catalogue()), "an empty task would hint at private cases"


def test_every_sample_case_works_without_an_ai_grader() -> None:
    code = {name for name, _ in BUILTIN_GRADERS}
    assert all({g.type for g in c.graders} & code for c in SampleLibrary(PACKS).choose(ALL))


def test_a_part_of_the_sample() -> None:
    library = SampleLibrary(PACKS)
    cards = TrellisChoice(sector="bfsi", subsector="payments", task="cards")
    assert {c.metadata["task"] for c in library.choose([cards])} == {"cards"}
    assert len(library.choose([cards, TrellisChoice(sector="bfsi", subsector="payments")])) == 5


@pytest.mark.parametrize(
    "choice",
    [
        {"sector": "healthcare"},
        {"sector": "bfsi", "subsector": "capital_markets"},
        {"sector": "bfsi", "subsector": "payments", "task": "wallets"},
    ],
)
def test_nothing_else_can_be_asked_for(choice: dict[str, str]) -> None:
    with pytest.raises(Invalid):
        SampleLibrary(PACKS).choose([TrellisChoice(**choice)])


def test_a_case_that_is_not_public_stops_the_library(tmp_path: Path) -> None:
    case = json.loads((PACKS / f"{SAMPLE}.jsonl").read_text().splitlines()[0])
    case["metadata"]["public_sample_eligible"] = False
    (tmp_path / f"{SAMPLE}.jsonl").write_text(json.dumps(case))
    (tmp_path / f"{SAMPLE}.places.yaml").write_text(f"{case['id']}: retail_banking.complaints")
    with pytest.raises(Unavailable):
        SampleLibrary(tmp_path).choose(ALL)


def test_a_missing_pack_is_said_plainly(tmp_path: Path) -> None:
    with pytest.raises(Unavailable, match="from its own folder"):
        SampleLibrary(tmp_path).catalogue()
