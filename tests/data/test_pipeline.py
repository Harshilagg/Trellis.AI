"""End-to-end over the fake 'demo' domain: proves nothing is BFSI-hard-coded."""

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from trellis_data.container import DataContainer, DataPaths
from trellis_data.domain.errors import DomainConfigError, DraftError, ExtractionError
from trellis_data.domain.models import DocumentSpec, DraftCase, SourceFormat
from trellis_data.quality.verification import VerificationReport
from trellis_data.sources.adapters.extractors.file_extractor import FileDocumentExtractor
from trellis_data.sources.adapters.extractors.loaders import html_to_text
from trellis_data.sources.adapters.xlsx_catalogue import XlsxCatalogue
from trellis_data.sources.licence import LicenceStatus
from trellis_data.storage.jsonl_store import read_jsonl
from trellis_data.storage.shared_cases import MemoryCases

runner = CliRunner()


def demo_cases(root: Path) -> list[DraftCase]:
    files = sorted((root / "cases").glob("*.jsonl"))
    return [c for path in files for c in read_jsonl(path, DraftCase)]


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


def test_guidance_injects_domain_rules_and_targets(demo_root: Path) -> None:
    guidance = DataContainer(DataPaths(demo_root)).guidance("demo")
    assert "**demo** domain" in guidance
    assert "never a real library's name" in guidance
    assert '"borrowing": 2' in guidance
    assert "{{" not in guidance


def test_unknown_domain(demo_root: Path) -> None:
    with pytest.raises(DomainConfigError, match="unknown domain"):
        DataContainer(DataPaths(demo_root)).configs.load("nope")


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


def _verify(container: DataContainer, root: Path) -> VerificationReport:
    return container.verify(MemoryCases(demo_cases(root))).execute("demo")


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
    assert _self_test_issues(_verify(container, demo_root)) == []

    manual = demo_root / "cases/borrowing.jsonl"
    rows = [json.loads(line) for line in manual.read_text().splitlines()]
    rows[0]["bad_answers"] = ["You may borrow 6 books for 14 days, or more."]  # slips through
    rows[0]["expected_answer"] = "Up to six books, for 14 days."  # fails its own regex
    rows[1]["graders"] = [g for g in rows[1]["graders"] if g["type"] == "llm_judge"]
    manual.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert sorted(_self_test_issues(_verify(container, demo_root))) == [
        ("demo-borrowing-001", "self_test_bad", "error"),
        ("demo-borrowing-001", "self_test_key", "error"),
        ("demo-borrowing-002", "code_grader_missing", "error"),
    ]


def test_verify_without_grader_skips_self_test(demo_root: Path) -> None:
    container = DataContainer(DataPaths(demo_root))
    container.ingest().execute("demo")
    report = _verify(container, demo_root)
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


def test_a_drafting_file_is_only_accepted_in_the_working_folder(
    demo_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRELLIS_HOME", str(tmp_path / "home"))
    container = DataContainer(DataPaths(demo_root))
    with pytest.raises(DraftError, match="belong in"):
        container.new_cases("demo", demo_root / "cases" / "food.jsonl")
    with pytest.raises(DraftError, match="no such file"):
        container.new_cases("demo", container.working_files / "x.jsonl")


def test_source_records_become_sections(tmp_path: Path) -> None:
    rows = [
        {"id": f"{p}-1", "title": p, "content": {"text": f"text {p}"}, "source_url": "u"}
        for p in ("a", "b")
    ]
    (tmp_path / "r.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    spec = DocumentSpec(
        doc_id="d", title="D", path="r.jsonl", format=SourceFormat.RECORDS, record_prefix="a-"
    )
    [section] = FileDocumentExtractor(tmp_path).extract(spec)
    assert (section.section_id, section.text) == ("1", "text a")
    (tmp_path / "r.jsonl").write_text('{"id": "a-1"}')
    with pytest.raises(ExtractionError, match="source records"):
        FileDocumentExtractor(tmp_path).extract(spec)


def test_shipped_domains_load_and_share_documents() -> None:
    loader = DataContainer(DataPaths(Path(__file__).parents[2])).configs
    owners = {d.doc_id: d.shared_from for d in loader.load("healthcare").documents}
    assert owners["master_circular_2024"] == "bfsi" and owners["icmr_stw"] == ""
    assert not any(d.shared_from for d in loader.load("bfsi").documents)
