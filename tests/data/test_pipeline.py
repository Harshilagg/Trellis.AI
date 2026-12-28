"""End-to-end over the fake 'demo' domain: proves nothing is BFSI-hard-coded."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from trellis_core.domain.cases import Message
from trellis_data.container import DataContainer, DataPaths
from trellis_data.domain.errors import DomainConfigError, DraftError
from trellis_data.drafting.adapters.llm import LLMDrafter, parse_cases
from trellis_data.sources.adapters.extractors.loaders import html_to_text
from trellis_data.sources.adapters.xlsx_catalogue import XlsxCatalogue
from trellis_data.sources.licence import LicenceStatus

runner = CliRunner()


def test_catalogue_reads_both_sheets(demo_root: Path) -> None:
    registry = XlsxCatalogue(
        demo_root / "data" / "catalogue.xlsx", documents_sheet="India sources"
    ).read()
    statuses = {d.name: d.status for d in registry.datasets}
    assert statuses == {
        "Open Set": LicenceStatus.ALLOWED,
        "Copyleft Set": LicenceStatus.SHARE_ALIKE,
        "Closed Set": LicenceStatus.REFUSED,
        "Murky Set": LicenceStatus.REFUSED,
    }
    assert registry.datasets[0].link == "https://example.org/open"
    assert [d.source for d in registry.documents] == ["Demo rules"]


def test_html_to_text_skips_scripts_and_styles() -> None:
    text = html_to_text("<style>x{}</style><script>bad()</script><p>Hello</p><p>World</p>")
    assert text.split() == ["Hello", "World"]


def test_ingest_demo_domain(demo_root: Path) -> None:
    container = DataContainer(DataPaths(demo_root))
    results = {r.doc_id: r for r in container.ingest().execute("demo")}
    assert {k: r.error for k, r in results.items()} == {"library_rules": None, "cafe_faq": None}
    sections = {(s.doc_id, s.section_id): s for s in container.sections.load("demo")}
    assert set(sections) == {
        ("cafe_faq", "1"),
        ("cafe_faq", "2"),
        ("library_rules", "preamble"),
        ("library_rules", "1"),
        ("library_rules", "2"),
        ("library_rules", "3"),
        ("library_rules", "appendix-a/1"),
    }
    first = sections[("library_rules", "1")]
    assert (
        first.text == "1. A member may borrow up to 6 books at a time. The loan period is 14 days."
    )
    assert first.title == "Part I - Borrowing"
    assert first.domain_fields == {"venue": "library"}
    assert sections[("cafe_faq", "1")].flags == ["definitions_only"]
    assert all("Menu" not in s.text for s in sections.values())


def test_manual_drafter_round_trip(demo_root: Path) -> None:
    container = DataContainer(DataPaths(demo_root))
    container.ingest().execute("demo")
    cases = container.draft().execute("demo")
    assert [c.id for c in cases] == ["demo-borrowing-001", "demo-borrowing-002", "demo-food-001"]
    stored = (demo_root / "data" / "interim" / "demo" / "drafts.jsonl").read_text("utf-8")
    assert len(stored.splitlines()) == 3


def test_draft_rejects_unknown_topic(demo_root: Path) -> None:
    path = demo_root / "data" / "interim" / "demo" / "manual" / "food.jsonl"
    path.write_text(path.read_text().replace('"category": "food"', '"category": "drinks"'))
    with pytest.raises(DraftError, match="unknown domain or topic"):
        DataContainer(DataPaths(demo_root)).draft().execute("demo")


def test_guidance_injects_domain_rules_and_targets(demo_root: Path) -> None:
    guidance = DataContainer(DataPaths(demo_root)).guidance("demo")
    assert "**demo** domain" in guidance
    assert "never a real library's name" in guidance
    assert '"borrowing": 2' in guidance
    assert "{{" not in guidance


def test_unknown_domain(demo_root: Path) -> None:
    with pytest.raises(DomainConfigError, match="unknown domain"):
        DataContainer(DataPaths(demo_root)).configs.load("nope")


class FakeModel:
    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls: list[Sequence[Message]] = []

    @property
    def name(self) -> str:
        return "fake"

    async def complete(self, messages: Sequence[Message]) -> str:
        self.calls.append(messages)
        return self.reply


def test_llm_drafter_stub_parses_valid_lines_only(demo_root: Path) -> None:
    container = DataContainer(DataPaths(demo_root))
    container.ingest().execute("demo")
    good = (demo_root / "data" / "interim" / "demo" / "manual" / "food.jsonl").read_text().strip()
    model = FakeModel(f'Here you go:\n```json\n{good}\n{{"id": "broken"}}\n```')
    drafter = LLMDrafter(model, prompt="Domain {{domain}}\n{{domain_rules}}", batch_size=10)
    cases = drafter.draft(container.configs.load("demo"), container.sections.load("demo"))
    assert [c.id for c in cases] == ["demo-food-001"]
    system = model.calls[0][0].content
    assert "Domain demo" in system and "the library" in system
    assert parse_cases("no json here") == []


def test_cli_ingest_and_registry(demo_root: Path) -> None:
    from trellis_cli.main import app

    result = runner.invoke(app, ["data", "ingest", "--domain", "demo", "--root", str(demo_root)])
    assert result.exit_code == 0, result.output
    assert "library_rules" in result.output
    result = runner.invoke(app, ["data", "registry", "--root", str(demo_root)])
    assert result.exit_code == 0, result.output
    assert "1 allowed, 1 share-alike, 2 refused" in result.output
    result = runner.invoke(app, ["data", "ingest", "--domain", "nope", "--root", str(demo_root)])
    assert result.exit_code == 2
    lines = (
        (demo_root / "data/interim/demo/sections/cafe_faq.sections.jsonl").read_text().splitlines()
    )
    assert json.loads(lines[0])["doc_id"] == "cafe_faq"


def _self_test_issues(report: Any) -> list[tuple[str, str, str]]:
    return [
        (i.case_id, i.check, i.severity.value)
        for i in report.issues
        if i.check.startswith(("self_test", "bad_answers", "code_grader")) and i.case_id != "*"
    ]


def test_verify_self_test_with_evals_graders(demo_root: Path) -> None:
    from trellis_cli.grading import EvalsCaseGrader

    container = DataContainer(DataPaths(demo_root), case_grader=EvalsCaseGrader())
    container.ingest().execute("demo")
    container.draft().execute("demo")
    assert _self_test_issues(container.verify().execute("demo")) == []

    manual = demo_root / "data/interim/demo/manual/borrowing.jsonl"
    rows = [json.loads(line) for line in manual.read_text().splitlines()]
    rows[0]["bad_answers"] = ["You may borrow 6 books for 14 days, or more."]  # slips through
    rows[0]["expected_answer"] = "Up to six books, for 14 days."  # fails its own regex
    rows[1]["graders"] = [g for g in rows[1]["graders"] if g["type"] == "llm_judge"]
    manual.write_text("".join(json.dumps(r) + "\n" for r in rows))
    container.draft().execute("demo")
    assert sorted(_self_test_issues(container.verify().execute("demo"))) == [
        ("demo-borrowing-001", "self_test_bad", "error"),
        ("demo-borrowing-001", "self_test_key", "error"),
        ("demo-borrowing-002", "code_grader_missing", "error"),
    ]


def test_verify_without_grader_skips_self_test(demo_root: Path) -> None:
    container = DataContainer(DataPaths(demo_root))
    container.ingest().execute("demo")
    container.draft().execute("demo")
    report = container.verify().execute("demo")
    assert ("*", "self_test", "info") in [
        (i.case_id, i.check, i.severity.value) for i in report.issues
    ]


def test_evals_case_grader_skips_llm_judge() -> None:
    from trellis_cli.grading import EvalsCaseGrader
    from trellis_core.domain.cases import GraderSpec, TestCase
    from trellis_core.domain.enums import Category

    grader = EvalsCaseGrader()
    hit = GraderSpec(type="regex_match", params={"pattern": r"T\s*\+\s*5"})
    tc = TestCase(id="x", category=Category.GROUNDEDNESS, input="q", graders=[hit])
    assert grader.grade(tc, "within T + 5 days", hit) is True
    assert grader.grade(tc, "within T + 1 day", hit) is False
    assert grader.grade(tc, "x", GraderSpec(type="llm_judge", params={"rubric": "r"})) is None
