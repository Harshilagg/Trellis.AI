"""Reads the source catalogue .xlsx with the standard library (zip + XML), no openpyxl."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from trellis_data.domain.errors import DataError
from trellis_data.sources.licence import DocumentSource, PublicDataset, Registry

_NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
_REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_T = f"{{{_NS['m']}}}t"

DATASET_COLUMNS = {
    "Name": "name",
    "Domain": "domain",
    "Commercial use": "commercial_use",
    "Licence": "licence",
    "What it tests": "what_it_tests",
    "Access": "access",
    "Size": "size",
    "Languages": "languages",
    "Link": "link",
    "Notes for Trellis": "notes",
    "Notes": "notes",
}
DOCUMENT_COLUMNS = {
    "Source": "source",
    "Publisher": "publisher",
    "What it holds": "holds",
    "How Trellis uses it": "use",
    "Reuse terms": "reuse_terms",
    "Link": "link",
}


def _column_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref)
    index = 0
    for char in letters.group(0) if letters else "A":
        index = index * 26 + ord(char) - 64
    return index - 1


def read_sheets(path: Path) -> dict[str, list[list[str]]]:
    """Return every sheet as rows of strings (empty cells as '')."""
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise DataError(f"cannot open catalogue {path}: {exc}") from exc
    with archive:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
            shared = [
                "".join(t.text or "" for t in si.iter(_T)) for si in root.findall("m:si", _NS)
            ]
        rels = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {r.get("Id"): r.get("Target", "") for r in rels.iter(f"{_REL_NS}Relationship")}
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        sheets: dict[str, list[list[str]]] = {}
        for sheet in workbook.iterfind("m:sheets/m:sheet", _NS):
            target = targets[sheet.get(f"{{{_NS['r']}}}id")].lstrip("/")
            member = target if target.startswith("xl/") else f"xl/{target}"
            sheets[sheet.get("name", "")] = _rows(archive.read(member), shared)
    return sheets


def _rows(xml: bytes, shared: list[str]) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in ElementTree.fromstring(xml).iter(f"{{{_NS['m']}}}row"):
        cells: dict[int, str] = {}
        for cell in row.findall("m:c", _NS):
            kind, value = cell.get("t"), cell.find("m:v", _NS)
            if kind == "inlineStr":
                text = "".join(t.text or "" for t in cell.iter(_T))
            elif value is None or value.text is None:
                text = ""
            else:
                text = shared[int(value.text)] if kind == "s" else value.text
            cells[_column_index(cell.get("r", "A"))] = text.strip()
        if cells:
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return rows


def _records(rows: list[list[str]], columns: dict[str, str]) -> list[dict[str, str]]:
    if not rows:
        return []
    header = [columns.get(h.strip(), "") for h in rows[0]]
    records = []
    for row in rows[1:]:
        record = {key: value for key, value in zip(header, row, strict=False) if key}
        if any(record.values()):
            records.append(record)
    return records


class XlsxCatalogue:
    """CatalogueReader for the Trellis data source catalogue workbook."""

    def __init__(
        self,
        path: Path,
        datasets_sheet: str = "Public datasets",
        documents_sheet: str | None = None,
    ) -> None:
        self._path = path
        self._datasets_sheet = datasets_sheet
        self._documents_sheet = documents_sheet

    def read(self) -> Registry:
        """Parse the datasets sheet and (if present) the document-sources sheet."""
        sheets = read_sheets(self._path)
        if self._datasets_sheet not in sheets:
            raise DataError(f"catalogue has no sheet {self._datasets_sheet!r}")
        datasets = [
            PublicDataset(**r) for r in _records(sheets[self._datasets_sheet], DATASET_COLUMNS)
        ]
        documents: list[DocumentSource] = []
        if self._documents_sheet and self._documents_sheet in sheets:
            rows = _records(sheets[self._documents_sheet], DOCUMENT_COLUMNS)
            documents = [DocumentSource(**r) for r in rows]
        return Registry(datasets=datasets, documents=documents)
