"""Load a source document's plain text from txt, HTML (stdlib parser) or PDF (pypdf)."""

from __future__ import annotations

import json
from html.parser import HTMLParser
from pathlib import Path

from trellis_data.domain.errors import ExtractionError
from trellis_data.domain.models import DocumentSpec, Section, SourceFormat

_BLOCK_TAGS = {
    "p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
    "table", "section", "article", "header", "footer", "dt", "dd", "ul", "ol",
}  # fmt: skip
_SKIP_TAGS = {"script", "style", "noscript", "svg", "head"}


class _TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip += 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")
        elif tag in {"td", "th"}:
            self.parts.append(" | ")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    """Visible text of an HTML page, one block element per line."""
    parser = _TextParser()
    parser.feed(html)
    return "".join(parser.parts)


def pdf_to_text(path: Path) -> str:
    """Text of every page of a PDF, pages separated by newlines."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ExtractionError("pypdf is required to read PDFs") from exc
    try:
        reader = PdfReader(path)
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as exc:  # pypdf raises many exception types on malformed files
        raise ExtractionError(f"cannot read PDF {path.name}: {exc}") from exc


def load_records(path: Path, spec: DocumentSpec) -> list[Section]:
    """One section per record whose id starts with spec.record_prefix."""
    if not path.is_file():
        raise ExtractionError(f"source file not found: {path}")
    sections = []
    try:
        for line in path.read_text("utf-8").splitlines():
            row = json.loads(line)
            if row["id"].startswith(spec.record_prefix):
                sections.append(
                    Section(
                        doc_id=spec.doc_id,
                        section_id=row["id"].removeprefix(spec.record_prefix),
                        title=row["title"],
                        text=row["content"]["text"],
                        effective_date=spec.effective_date,
                        source_url=row["source_url"],
                        flags=spec.flags,
                        domain_fields={**spec.domain_fields, "as_of": row.get("as_of")},
                    )
                )
    except (ValueError, KeyError, TypeError) as exc:
        raise ExtractionError(f"{path.name} is not a file of source records") from exc
    return sections


def load_text(path: Path, fmt: SourceFormat) -> str:
    """Plain text of a source file in the given format."""
    if not path.is_file():
        raise ExtractionError(f"source file not found: {path}")
    if fmt is SourceFormat.PDF:
        return pdf_to_text(path)
    raw = path.read_text(encoding="utf-8", errors="replace")
    return html_to_text(raw) if fmt is SourceFormat.HTML else raw
