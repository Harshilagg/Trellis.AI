"""Verification rules on hand-built configs and sections (no real sources)."""

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from trellis_core.domain.cases import GraderSpec, TestCase
from trellis_data.domain.models import (
    Applicability,
    DocumentSpec,
    DomainConfig,
    DraftCase,
    Section,
    SourceFormat,
    SourceRef,
    TopicWeights,
)
from trellis_data.domain.text import looks_clean, sentence_count
from trellis_data.quality.verification import (
    Severity,
    check_duplicates,
    check_mix,
    check_self_test,
    check_sources,
    check_structure,
)

TEXT = "Refunds are due within 5 days. Late refunds earn 2 coins per day. Ask at the desk."


def doc(**kw: Any) -> DocumentSpec:
    base: dict[str, Any] = {
        "doc_id": "rules",
        "title": "Rules",
        "path": "x",
        "format": SourceFormat.TXT,
    }
    return DocumentSpec(**(base | kw))


def config(*docs: DocumentSpec, overlays: dict[str, float] | None = None) -> DomainConfig:
    weights = TopicWeights(target_total=4, topics={"a": 0.5, "b": 0.5}, overlays=overlays or {})
    return DomainConfig(name="demo", region="x", documents=list(docs) or [doc()], weights=weights)


SECTIONS = {("rules", "1"): Section(doc_id="rules", section_id="1", title="t", text=TEXT)}


def case(cid: str = "c-1", **kw: Any) -> DraftCase:
    base: dict[str, Any] = {
        "id": cid,
        "domain": "demo",
        "category": "a",
        "question": "How fast are refunds paid back to members?",
        "expected_answer": "Within 5 days.",
        "rubric": ["one", "two"],
        "graders": [GraderSpec(type="contains_any", params={"values": ["5"]})],
        "source": SourceRef(doc_id="rules", section_id="1", quote="Refunds are due within 5 days."),
        "as_of_date": date(2030, 1, 1),
        "good_answers": ["They come back in 5 days."],
    }
    return DraftCase(**(base | kw))


def checks(issues: list[Any]) -> set[str]:
    return {i.check for i in issues if i.severity is Severity.ERROR}


def test_clean_case_passes() -> None:
    assert checks(check_sources([case()], config(), SECTIONS)) == set()


def test_quote_and_number_rules() -> None:
    bad_quote = case(
        source=SourceRef(doc_id="rules", section_id="1", quote="Refunds are due within 9 days.")
    )
    bad_number = case(expected_answer="Within 7 days.")
    missing = case(source=SourceRef(doc_id="rules", section_id="99", quote="x"))
    assert checks(check_sources([bad_quote], config(), SECTIONS)) == {
        "quote_verbatim",
        "numbers_in_quote",
    }
    assert checks(check_sources([bad_number], config(), SECTIONS)) == {"numbers_in_quote"}
    assert checks(check_sources([missing], config(), SECTIONS)) == {"section_exists"}


def test_document_citation_rules() -> None:
    three = case(
        source=SourceRef(doc_id="rules", section_id="1", quote=TEXT), expected_answer="Soon."
    )
    assert checks(check_sources([three], config(doc(max_quote_sentences=2)), SECTIONS)) == {
        "quote_sentences"
    }
    assert checks(check_sources([case()], config(doc(exclude_sections=[1])), SECTIONS)) == {
        "excluded_section"
    }
    excluded = config(doc(excluded_when={"tier": ["gold"]}))
    assert checks(check_sources([case(domain_fields={"tier": "gold"})], excluded, SECTIONS)) == {
        "excluded_when"
    }
    assert (
        checks(check_sources([case(domain_fields={"tier": "basic"})], excluded, SECTIONS)) == set()
    )
    definitions = config(doc(flags=["definitions_only"]))
    assert checks(check_sources([case()], definitions, SECTIONS)) == {"definitions_only"}
    assert (
        checks(check_sources([case(subcategory="definition of refund")], definitions, SECTIONS))
        == set()
    )


def test_applicability_date_windows() -> None:
    rule = Applicability(field="event_date", sections=["1"], until=date(2030, 12, 31))
    cfg = config(doc(applicability=[rule]))
    assert (
        checks(check_sources([case(domain_fields={"event_date": "2030-06-01"})], cfg, SECTIONS))
        == set()
    )
    assert checks(
        check_sources([case(domain_fields={"event_date": "2031-01-01"})], cfg, SECTIONS)
    ) == {"applicability"}
    assert checks(check_sources([case()], cfg, SECTIONS)) == {"applicability"}  # date missing


def test_ocr_quotes_must_be_clean() -> None:
    assert looks_clean("Motor insurance gives protection to the vehicle owner.")
    assert not looks_clean("Ilyou have a grievance")
    assert not looks_clean("insurance L i _J company")
    noisy = {
        ("rules", "1"): Section(
            doc_id="rules", section_id="1", title="t", text="Refunds _J are due within 5 days."
        )
    }
    quote = SourceRef(doc_id="rules", section_id="1", quote="Refunds _J are due within 5 days.")
    assert checks(check_sources([case(source=quote)], config(doc(flags=["ocr_text"])), noisy)) == {
        "quote_clean"
    }


def test_sentence_count() -> None:
    assert sentence_count("One. Two! Three?") == 3
    assert sentence_count("No full stop") == 1


def test_structure_checks() -> None:
    judge = GraderSpec(type="llm_judge", params={"rubric": "ok"})
    cases = [case("c-1", graders=[judge]), case("c-1"), case("c-3", category="zzz")]
    found = checks(check_structure(cases, config(), frozenset({"contains_any", "llm_judge"})))
    assert found == {"unique_id", "topic", "judge_share"}
    unknown = check_structure(
        [case(graders=[GraderSpec(type="magic")])], config(), frozenset({"x"})
    )
    assert checks(unknown) == {"grader_type"}


def test_duplicates_and_mix() -> None:
    a, b = case("c-1"), case("c-2")
    assert checks(check_duplicates([a, b])) == {"near_duplicate"}
    cfg = config(overlays={"behaviour=trap": 0.5})
    rows, issues = check_mix([a, b], cfg)
    assert checks(issues) == {"overlay_mix"}
    assert any(i.severity is Severity.INFO for i in issues)  # topic b missing -> partial
    assert [r.enforced for r in rows if r.name.startswith("topic=")] == [False, False]


# ---------------------------------------------------------------- quotes list


def test_quotes_list_each_verified_and_numbers_from_union() -> None:
    two = SourceRef(
        doc_id="rules",
        section_id="1",
        quotes=["Refunds are due within 5 days.", "Late refunds earn 2 coins per day."],
    )
    ok = case(expected_answer="Within 5 days, then 2 coins per day.", source=two)
    assert checks(check_sources([ok], config(), SECTIONS)) == set()
    bad = SourceRef(
        doc_id="rules", section_id="1", quotes=["Refunds are due within 5 days.", "Invented."]
    )
    issues = check_sources([case(source=bad)], config(), SECTIONS)
    assert [i.message for i in issues if i.check == "quote_verbatim"] == [
        "quote 2 not found in rules §1"
    ]


def test_source_ref_needs_exactly_one_form_and_at_most_two_quotes() -> None:
    with pytest.raises(ValidationError):
        SourceRef(doc_id="d", section_id="1")
    with pytest.raises(ValidationError):
        SourceRef(doc_id="d", section_id="1", quote="a", quotes=["b"])
    with pytest.raises(ValidationError):
        SourceRef(doc_id="d", section_id="1", quotes=["a", "b", "c"])
    with pytest.raises(ValidationError, match="61 words"):
        case(source=SourceRef(doc_id="d", section_id="1", quotes=["ok", "w " * 61]))


# ---------------------------------------------------------------- self-test


class SubstringGrader:
    """Fake CaseGrader: contains_any / not_contains on lowercase text; judges skipped."""

    def grade(self, case: TestCase, answer: str, grader: GraderSpec) -> bool | None:
        values = [v.lower() for v in grader.params.get("values", [])]
        hit = any(v in answer.lower() for v in values)
        if grader.type == "contains_any":
            return hit
        if grader.type == "not_contains":
            return not hit
        return None


def found(issues: list[Any]) -> set[tuple[str, str]]:
    return {(i.check, i.severity.value) for i in issues if i.severity is not Severity.INFO}


def test_self_test_key_must_pass_and_bad_answers_must_fail() -> None:
    good = case(bad_answers=["Within 9 days."])
    assert found(check_self_test([good], SubstringGrader())) == set()
    assert found(check_self_test([case()], SubstringGrader())) == {("bad_answers_missing", "error")}
    key_fails = case(expected_answer="Within five days.", bad_answers=["Within 9 days."])
    assert found(check_self_test([key_fails], SubstringGrader())) == {("self_test_key", "error")}
    slips = case(bad_answers=["Not within 5 days."])  # repeats the key token
    assert found(check_self_test([slips], SubstringGrader())) == {("self_test_bad", "error")}
    guarded = case(
        bad_answers=["Not within 5 days."],
        graders=[
            GraderSpec(type="contains_any", params={"values": ["5"]}),
            GraderSpec(type="not_contains", params={"values": ["not"]}),
        ],
    )
    assert found(check_self_test([guarded], SubstringGrader())) == set()


def test_self_test_judge_backstop_and_code_grader_required() -> None:
    judge = GraderSpec(type="llm_judge", params={"rubric": "r"})
    backed = case(bad_answers=["Not within 5 days."], graders=[*case().graders, judge])
    assert found(check_self_test([backed], SubstringGrader())) == {("self_test_bad", "warning")}
    judge_only = case(bad_answers=["x"], graders=[judge])
    assert found(check_self_test([judge_only], SubstringGrader())) == {
        ("code_grader_missing", "error")
    }


def test_self_test_good_answers_must_pass() -> None:
    ok = case(bad_answers=["Within 9 days."], good_answers=["Paid within five days (5)."])
    assert found(check_self_test([ok], SubstringGrader())) == set()
    missing = case(bad_answers=["Within 9 days."], good_answers=[])
    assert found(check_self_test([missing], SubstringGrader())) == {
        ("good_answers_missing", "error")
    }
    strict = case(bad_answers=["Within 9 days."], good_answers=["Within five days."])
    assert found(check_self_test([strict], SubstringGrader())) == {("self_test_good", "error")}
    judge = GraderSpec(type="llm_judge", params={"rubric": "r"})
    backed = case(
        bad_answers=["Within 9 days."],
        good_answers=["Within five days."],
        graders=[*case().graders, judge],
    )
    assert found(check_self_test([backed], SubstringGrader())) == {("self_test_good", "warning")}


def test_confidential_source_must_be_kept_out_of_public_samples() -> None:
    secret = config(doc(flags=["confidential_source"]))
    assert checks(check_sources([case()], secret, SECTIONS)) == {"public_sample"}
    hidden = case(public_sample_eligible=False)
    assert checks(check_sources([hidden], secret, SECTIONS)) == set()


def test_literal_grader_values_must_not_look_like_regex() -> None:
    from trellis_data.quality.verification import check_structure, regex_like

    assert regex_like("insurer (must|has to) pay")
    assert regex_like(r"\b45 days") and regex_like("[0-9]") and regex_like("pay.*now")
    assert not regex_like("crpc@rbi.org.in") and not regex_like("can't charge")
    bad = case(graders=[GraderSpec(type="contains_any", params={"values": ["a|b"]})])
    ok = case(graders=[GraderSpec(type="regex_match", params={"pattern": "a|b"})])
    assert {i.check for i in check_structure([bad], config(), None)} == {"literal_regex"}
    assert {i.check for i in check_structure([ok], config(), None)} == set()
