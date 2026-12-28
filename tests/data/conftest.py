"""Fixtures for trellis_data tests: a copy of the demo project and a tiny catalogue."""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

import pytest

FIXTURE_ROOT = Path(__file__).parents[1] / "fixtures" / "data"
REPO_PROMPTS = Path(__file__).parents[2] / "prompts"

DATASETS = [
    ["Name", "Domain", "Commercial use", "Licence", "Link", "Notes for Trellis"],
    ["Open Set", "Finance", "Yes", "CC-BY-4.0", "https://example.org/open", ""],
    ["Copyleft Set", "QA", "Yes, share-alike", "CC-BY-SA-4.0", "https://example.org/sa", ""],
    ["Closed Set", "Legal", "No", "CC-BY-NC-4.0", "https://example.org/nc", ""],
    ["Murky Set", "Safety", "Check terms", "Not stated", "", "card conflict"],
]
DOCUMENTS = [["Source", "Publisher", "Link"], ["Demo rules", "Demo Library", "https://example.org"]]


def _sheet_xml(rows: list[list[str]], shared: list[str]) -> str:
    out = []
    for r, row in enumerate(rows, 1):
        cells = []
        for c, value in enumerate(row):
            if not value:
                continue
            shared.append(value)
            cells.append(f'<c r="{chr(65 + c)}{r}" t="s"><v>{len(shared) - 1}</v></c>')
        out.append(f'<row r="{r}">{"".join(cells)}</row>')
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    return f'<worksheet xmlns="{ns}"><sheetData>{"".join(out)}</sheetData></worksheet>'


def write_xlsx(path: Path, sheets: dict[str, list[list[str]]]) -> Path:
    """Write a minimal but valid .xlsx with shared strings."""
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pns = "http://schemas.openxmlformats.org/package/2006/relationships"
    shared: list[str] = []
    with zipfile.ZipFile(path, "w") as z:
        entries, rels = [], []
        for i, (name, rows) in enumerate(sheets.items(), 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", _sheet_xml(rows, shared))
            entries.append(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>')
            rels.append(f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml" Type="ws"/>')
        z.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{ns}" xmlns:r="{rns}">'
            f"<sheets>{''.join(entries)}</sheets></workbook>",
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<Relationships xmlns="{pns}">{"".join(rels)}</Relationships>',
        )
        sis = "".join(f"<si><t>{s}</t></si>" for s in shared)
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{ns}">{sis}</sst>')
    return path


@pytest.fixture
def demo_root(tmp_path: Path) -> Path:
    """A writable copy of the demo project (config, raw docs, manual cases, prompts, catalogue)."""
    root = tmp_path / "project"
    shutil.copytree(FIXTURE_ROOT, root)
    shutil.copytree(REPO_PROMPTS, root / "prompts")
    write_xlsx(
        root / "data" / "catalogue.xlsx", {"Public datasets": DATASETS, "India sources": DOCUMENTS}
    )
    return root
