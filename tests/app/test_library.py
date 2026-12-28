"""Which Trellis cases a client may run, and the catalogue made from the taxonomy."""

import pytest

pytest.importorskip("google.cloud.firestore", reason="the case helpers need the firestore extra")

from tests.data.test_case_stores import TREE, stored
from tests.data.test_shared_store import tagged
from trellis_api.library import TrellisLibrary
from trellis_app.domain.errors import Invalid, Unavailable
from trellis_app.domain.models import TrellisChoice
from trellis_data.domain.errors import StorageError
from trellis_data.domain.models import ReviewStatus
from trellis_data.domain.tags import StoredCase, with_case


def library(*cases: StoredCase) -> TrellisLibrary:
    return TrellisLibrary(lambda: TREE, lambda: cases)


def test_only_reviewable_unrestricted_cases_reach_clients() -> None:
    draft = with_case(
        stored("c-5"), stored("c-5").case.model_copy(update={"review_status": ReviewStatus.DRAFT})
    )
    lib = library(
        stored("c-1"),
        stored("c-2", restricted=True),
        tagged("c-3", pool="for_sale"),
        tagged("c-4", use="reference"),
        draft,
        stored("c-6", task="prices"),
    )
    everything = lib.choose([TrellisChoice(sector="farming")])
    assert [c.id for c in everything] == ["c-1", "c-6"]
    assert everything[0].metadata["task"] == "seeds"
    prices = TrellisChoice(sector="farming", subsector="crops", task="prices")
    assert [c.id for c in lib.choose([prices])] == ["c-6"]
    assert [(r.task, r.cases) for r in lib.catalogue()] == [("seeds", 1), ("prices", 1)]


@pytest.mark.parametrize(
    "choice",
    [
        {"sector": "space"}, {"sector": "farming", "subsector": "x"},
        {"sector": "farming", "task": "seeds"},
        {"sector": "farming", "subsector": "crops", "task": "x"},
    ],
)  # fmt: skip
def test_unknown_places_are_refused(choice: dict[str, str]) -> None:
    with pytest.raises(Invalid):
        library().choose([TrellisChoice(**choice)])


def test_an_unreachable_store_is_said_plainly() -> None:
    def broken() -> list[StoredCase]:
        raise StorageError("no network")

    with pytest.raises(Unavailable, match="can't be read now"):
        TrellisLibrary(lambda: TREE, broken).catalogue()
