"""Built-in reporters. To add one: create a module, then add ONE line to BUILTIN_REPORTERS."""

from __future__ import annotations

from collections.abc import Callable

from trellis_evals.adapters.reporting.html_reporter import HtmlReporter
from trellis_evals.adapters.reporting.json_reporter import JsonReporter
from trellis_evals.adapters.reporting.markdown_reporter import MarkdownReporter
from trellis_evals.domain.ports import Reporter

BUILTIN_REPORTERS: list[tuple[str, Callable[[], Reporter]]] = [
    ("json", JsonReporter),
    ("markdown", MarkdownReporter),
    ("html", HtmlReporter),
]
