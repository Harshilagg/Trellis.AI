"""Taxonomy files, case tags, pool rules and the catalogue."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.data.test_verification import case
from trellis_data.config.yaml_taxonomy import load_firestore_config, load_taxonomy
from trellis_data.domain.errors import DomainConfigError, TagError
from trellis_data.domain.models import DraftCase, ReviewStatus
from trellis_data.domain.tags import CaseHome, CaseTags, StoredCase, Taxonomy, tag_cases
from trellis_data.sync.catalogue import catalogue

DUMMY = "version: 1\nsector: farming\ntitle: Farming\nsubsectors:\n"
DUMMY += "  crops:\n    title: Crops\n    tasks: [seeds, prices]\n"
OTHER = "Which documents does a tenant farmer need for seed support?"


@pytest.fixture
def farming(tmp_path: Path) -> Taxonomy:
    (tmp_path / "farming.yaml").write_text(DUMMY, "utf-8")
    return load_taxonomy(tmp_path)


def tag(
    cases: list[DraftCase],
    taxonomy: Taxonomy,
    homes: dict[str, CaseHome],
    public: frozenset[str] = frozenset(),
    secret: frozenset[str] = frozenset(),
) -> list[StoredCase]:
    return tag_cases(cases, homes, public, secret, {"rules": "own work"}, taxonomy)


SEEDS = CaseHome(task="farming.crops.seeds")


def test_shipped_sectors_load() -> None:
    sectors = load_taxonomy().sectors
    assert set(sectors) == {"bfsi", "healthcare"}
    assert "gold_loans" in sectors["bfsi"].subsectors["lending"].tasks
    assert sectors["bfsi"].subsectors["capital_markets"].status == "later"
    assert not any(name == "complaints" for s in sectors.values() for name in s.subsectors)


def test_a_new_sector_needs_only_a_file(farming: Taxonomy) -> None:
    stored = tag([case("c-1")], farming, {"c-1": SEEDS})
    rows = {r.task: r for r in catalogue(stored, farming)}
    assert (rows["seeds"].cases, rows["seeds"].scorable) == (1, 1)
    assert rows["prices"].cases == 0  # the gap is listed


@pytest.mark.parametrize(
    ("home", "message"),
    [
        (CaseHome(task="farming.crops.tractors"), "unknown task"),
        (CaseHome(task="farming.dairy.milk"), "unknown subsector"),
        (CaseHome(task="farming.crops"), "needs a home"),
        (CaseHome(task="farming.crops.seeds", also_relevant_to=["farming.crops"]), "repeats"),
    ],
)
def test_wrong_homes_are_refused(farming: Taxonomy, home: CaseHome, message: str) -> None:
    with pytest.raises(TagError, match=message):
        tag([case("c-1")], farming, {"c-1": home})


def test_every_case_needs_exactly_one_home(farming: Taxonomy) -> None:
    with pytest.raises(TagError, match="c-1: needs a home"):
        tag([case("c-1")], farming, {})
    with pytest.raises(TagError, match="c-9: has a home but no case"):
        tag([case("c-1")], farming, {"c-1": SEEDS, "c-9": SEEDS})


def test_near_duplicates_cannot_sit_in_two_pools(farming: Taxonomy) -> None:
    twins = [case("c-1"), case("c-2")]
    homes = {"c-1": SEEDS, "c-2": SEEDS}
    with pytest.raises(TagError, match="near-duplicates"):
        tag(twins, farming, homes, public=frozenset({"c-1"}))
    tag([twins[0], case("c-2", question=OTHER)], farming, homes, public=frozenset({"c-1"}))


def test_confidential_source_makes_a_case_restricted(farming: Taxonomy) -> None:
    hidden = case("c-1", public_sample_eligible=False)
    [stored] = tag([hidden], farming, {"c-1": SEEDS}, secret=frozenset({"rules"}))
    assert stored.tags.restricted
    with pytest.raises(TagError, match="private_test"):
        tag([hidden], farming, {"c-1": SEEDS}, frozenset({"c-1"}), frozenset({"rules"}))


def test_external_cases_can_never_be_sold_or_public() -> None:
    base = dict(
        sector="a", subsector="b", task="c", language="en", source_id="s", licence="MIT",
        review_status="unreviewed", origin="external",
    )  # fmt: skip
    CaseTags.model_validate({**base, "pool": "private_test"})
    for pool in ("for_sale", "public"):
        with pytest.raises(ValidationError, match="external"):
            CaseTags.model_validate({**base, "pool": pool})
    with pytest.raises(ValidationError):
        CaseTags.model_validate({**base, "pool": "private_test", "licence": ""})


def test_review_changes_the_record_but_not_the_content(farming: Taxonomy) -> None:
    [before] = tag([case("c-1")], farming, {"c-1": SEEDS})
    accepted = case("c-1", review_status=ReviewStatus.ACCEPTED)
    [after] = tag([accepted], farming, {"c-1": SEEDS})
    assert before.content_hash == after.content_hash
    assert before.record_hash != after.record_hash


def test_bad_taxonomy_and_unsafe_caps_are_refused(tmp_path: Path) -> None:
    (tmp_path / "x.yaml").write_text("version: 1\nsector: x\ntitle: X\nsubsectors: {}\n")
    with pytest.raises(DomainConfigError):
        load_taxonomy(tmp_path)
    caps = tmp_path / "firestore.yaml"
    caps.write_text(
        "location: a\nedition: STANDARD\nmax_reads_per_day: 45000\n"
        "max_writes_per_day: 20000\nmax_deletes_per_day: 1\n"
    )
    with pytest.raises(DomainConfigError, match="max_writes_per_day"):
        load_firestore_config(caps)
