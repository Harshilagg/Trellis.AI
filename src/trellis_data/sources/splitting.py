"""Pure splitting of a document's plain text into citable sections, driven by SplitRules."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from trellis_data.domain.errors import ExtractionError
from trellis_data.domain.models import DocumentSpec, Section
from trellis_data.domain.text import normalise_ws

PREAMBLE = "preamble"
_HEADING_TRIM = " \t|“\"'"
MAX_ID_CHARS = 48
_ID_UNSAFE = re.compile(r"[^A-Za-z0-9.]+")


def slug(text: str) -> str:
    """Section-id-safe form: letters, digits and dots; anything else becomes '-'."""
    return _ID_UNSAFE.sub("-", text.strip()).strip("-.")[:MAX_ID_CHARS].rstrip("-.")


@dataclass
class _Draft:
    section_id: str
    title: str
    lines: list[str] = field(default_factory=list)


def _window(lines: list[str], spec: DocumentSpec) -> list[str]:
    rules = spec.split
    begin = 0
    if rules.start:
        pattern = re.compile(rules.start)
        hits = [i for i, line in enumerate(lines) if pattern.search(line)]
        if len(hits) < rules.start_occurrence:
            raise ExtractionError(f"{spec.doc_id}: start pattern {rules.start!r} not found")
        begin = hits[rules.start_occurrence - 1]
    end = len(lines)
    if rules.end:
        pattern = re.compile(rules.end)
        end = next((i for i in range(begin + 1, len(lines)) if pattern.search(lines[i])), end)
    return lines[begin:end]


def split_sections(text: str, spec: DocumentSpec) -> list[Section]:
    """Split text into sections: heading lines set context, unit lines start sections."""
    rules = spec.split
    drops = [re.compile(p) for p in rules.drop]
    lines = [ln for ln in text.splitlines() if ln.strip() and not any(d.search(ln) for d in drops)]
    heading_re = re.compile(rules.heading) if rules.heading else None
    unit_re = re.compile(rules.unit) if rules.unit else None

    drafts: list[_Draft] = []
    heading = spec.title
    key_scope = ""  # from a heading's named group 'key': scopes ids when numbering restarts
    scope = ""  # key_scope plus an optional nested 'sub' group (e.g. part-a/ii/)
    current = _Draft(PREAMBLE, heading)
    for line in _window(lines, spec):
        found = heading_re.search(line) if heading_re else None
        if found:
            heading = normalise_ws(line).strip(_HEADING_TRIM)
            groups = found.groupdict()
            if groups.get("key"):
                key_scope = f"{slug(groups['key']).lower()}/"
                scope = key_scope
            elif groups.get("sub"):
                scope = f"{key_scope}{slug(groups['sub']).lower()}/"
            elif "key" in groups or "sub" in groups:
                key_scope = scope = ""
            drafts.append(current)
            current = _Draft(f"{PREAMBLE}-{len(drafts)}", heading)
            continue
        unit = unit_re.search(line) if unit_re else None
        if unit:
            drafts.append(current)
            unit_id = next((g for g in unit.groups() if g), str(len(drafts)))
            current = _Draft(f"{scope}{rules.unit_prefix}{slug(unit_id)}", heading)
        current.lines.append(line)
    drafts.append(current)
    return _finalise(drafts, spec)


def _finalise(drafts: list[_Draft], spec: DocumentSpec) -> list[Section]:
    seen: dict[str, int] = {}
    sections: list[Section] = []
    for draft in drafts:
        body = normalise_ws(" ".join(draft.lines))
        if len(body) < spec.split.min_chars:
            continue
        base = PREAMBLE if draft.section_id.startswith(PREAMBLE) else draft.section_id
        seen[base] = seen.get(base, 0) + 1
        section_id = base if seen[base] == 1 else f"{base}~{seen[base]}"
        sections.append(
            Section(
                doc_id=spec.doc_id,
                section_id=section_id,
                title=draft.title,
                text=body,
                effective_date=spec.effective_date,
                source_url=spec.source_url,
                flags=list(spec.flags),
                domain_fields=dict(spec.domain_fields),
            )
        )
    if not sections:
        raise ExtractionError(f"{spec.doc_id}: no sections found")
    return sections
