"""Built-in reporters. To add one: create a module, then add ONE line to BUILTIN_REPORTERS."""

from __future__ import annotations

from collections.abc import Callable

from trellis_core.ports.evaluation import Reporter
from trellis_core.reporting.html_reporter import HtmlReporter
from trellis_core.reporting.json_reporter import JsonReporter
from trellis_core.reporting.markdown_reporter import MarkdownReporter

BUILTIN_REPORTERS: list[tuple[str, Callable[[], Reporter]]] = [
    ("json", JsonReporter),
    ("markdown", MarkdownReporter),
    ("html", HtmlReporter),
]
