"""Taxonomy files, case tags, pool rules and the catalogue."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.data.test_verification import case
from trellis_data.config.yaml_taxonomy import load_firestore_config, load_taxonomy
from trellis_data.domain.errors import DomainConfigError, TagError
from trellis_data.domain.models import DraftCase, ReviewStatus
from trellis_data.domain.tags import (
    CaseTags,
    NewCase,
    Pool,
    StoredCase,
    Taxonomy,
    not_scorable,
    tag_new,
    with_case,
)
from trellis_data.sync.catalogue import catalogue

DUMMY = "version: 1\nsector: farming\ntitle: Farming\nsubsectors:\n"
DUMMY += "  crops:\n    title: Crops\n    tasks: [seeds, prices]\n"
OTHER = "Which documents does a tenant farmer need for seed support?"


@pytest.fixture
def farming(tmp_path: Path) -> Taxonomy:
    (tmp_path / "farming.yaml").write_text(DUMMY, "utf-8")
    return load_taxonomy(tmp_path)


SEEDS = "farming.crops.seeds"


def tag(
    cases: list[DraftCase],
    taxonomy: Taxonomy,
    home: str = SEEDS,
    also: list[str] | None = None,
    secret: frozenset[str] = frozenset(),
) -> list[StoredCase]:
    new = [
        NewCase(
            home=home, also_relevant_to=also or [], case=c.model_copy(update={"domain": "farming"})
        )
        for c in cases
    ]
    return tag_new(new, secret, {"rules": "own work"}, taxonomy)


def test_shipped_sectors_load() -> None:
    sectors = load_taxonomy().sectors
    assert set(sectors) == {"bfsi", "healthcare"}
    assert "gold_loans" in sectors["bfsi"].subsectors["lending"].tasks
    assert sectors["bfsi"].subsectors["capital_markets"].status == "later"
    assert not any(name == "complaints" for s in sectors.values() for name in s.subsectors)


def test_a_new_case_is_a_private_draft_and_does_not_count(farming: Taxonomy) -> None:
    accepted = case("c-1", review_status=ReviewStatus.ACCEPTED)
    [stored] = tag([accepted], farming)  # whatever the file says
    assert stored.tags.review_status is stored.case.review_status is ReviewStatus.DRAFT
    assert (stored.tags.pool, stored.tags.reviewer_type) == (Pool.PRIVATE_TEST, "none")
    assert "draft" in (not_scorable(stored.tags) or "")
    rows = {r.task: r for r in catalogue([stored], farming)}
    assert (rows["seeds"].cases, rows["seeds"].drafts, rows["seeds"].scorable) == (1, 1, 0)
    assert rows["prices"].cases == 0  # the gap is listed

    reviewed = with_case(stored, accepted.model_copy(update={"domain": "farming"}))
    assert not_scorable(reviewed.tags) is None and reviewed.tags.reviewer_type == "human"


def test_a_doctors_case_says_so_before_it_is_reviewed(farming: Taxonomy) -> None:
    [stored] = tag([case("c-1", domain_fields={"reviewer": "doctor"})], farming)
    assert (stored.tags.reviewer_type, stored.tags.review_status) == ("doctor", ReviewStatus.DRAFT)


def test_approved_healthcare_tasks_exist() -> None:
    tree = load_taxonomy().sectors["healthcare"].subsectors
    assert "claim_settlement" in tree["health_insurance_claims"].tasks
    assert "prices_and_essential_list" in tree["medicines_devices"].tasks


@pytest.mark.parametrize(
    ("home", "also", "message"),
    [
        ("farming.crops.tractors", [], "unknown task"),
        ("farming.dairy.milk", [], "unknown subsector"),
        ("farming.crops", [], "unknown task"),
        ("bfsi.lending.nbfc", [], "domain is 'farming'"),
        (SEEDS, ["farming.crops"], "repeats"),
    ],
)
def test_wrong_homes_are_refused(
    farming: Taxonomy, home: str, also: list[str], message: str
) -> None:
    with pytest.raises(TagError, match=message):
        tag([case("c-1")], farming, home, also)


def test_an_id_is_used_once(farming: Taxonomy) -> None:
    with pytest.raises(TagError, match="c-1: used twice"):
        tag([case("c-1"), case("c-1", question=OTHER)], farming)


def test_confidential_source_makes_a_case_restricted(farming: Taxonomy) -> None:
    hidden = case("c-1", public_sample_eligible=False)
    [stored] = tag([hidden], farming, secret=frozenset({"rules"}))
    assert stored.tags.restricted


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
    [before] = tag([case("c-1")], farming)
    after = with_case(
        before, before.case.model_copy(update={"review_status": ReviewStatus.ACCEPTED})
    )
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
