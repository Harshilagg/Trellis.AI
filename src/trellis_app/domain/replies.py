"""Find the answer in a reply whose shape Trellis doesn't know."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from trellis_app.domain.models import AnswerPlace

MOST = 5
SHOWN = 300
# what systems usually call their answer, best first
USUAL = ("answer", "reply", "response", "output", "text", "content", "message", "result")
# fields that hold what an answer was made from, never the answer
ASIDE = frozenset(
    {"steps", "trace", "tool_calls", "sources", "citations", "documents", "passages", "chunks",
     "context", "history"}
)  # fmt: skip
PLAIN_KEY = re.compile(r"^[^.\[\]$]+$")
NOT_WORDS = re.compile(r"^(https?://\S+|\S*\d\S*|[a-z0-9_.-]+)$")  # addresses, ids, codes


def _texts(value: Any, path: str = "$", key: str = "") -> Iterator[tuple[str, str, str]]:
    """Every text with its path and the name of the field that holds it."""
    if isinstance(value, dict):
        for name, inner in value.items():
            # the path syntax has no quoting, so other names can't be pointed at
            if PLAIN_KEY.match(name) and name.lower() not in ASIDE:
                yield from _texts(inner, f"{path}.{name}", name)
    elif isinstance(value, list):
        for n, inner in enumerate(value[:20]):
            yield from _texts(inner, f"{path}[{n}]", key)
    elif isinstance(value, str) and value.strip():
        yield path, key.lower(), value.strip()


def answer_places(reply: Any, question: str, steps_at: str | None = None) -> list[AnswerPlace]:
    """Likely places of the answer, best first. Not the question sent back, or text in the steps."""
    found = []
    for path, key, text in _texts(reply):
        if steps_at and re.match(re.escape(steps_at) + r"(?=[.\[]|$)", path):
            continue
        rank = USUAL.index(key) if key in USUAL else len(USUAL)
        if text == question or (rank == len(USUAL) and NOT_WORDS.match(text)):
            continue
        found.append((rank, -len(text), path, text))
    return [AnswerPlace(path=p, text=t[:SHOWN]) for _, _, p, t in sorted(found)[:MOST]]


def the_answer_place(places: list[AnswerPlace]) -> str | None:
    """The one place that has a usual name. None if a person has to choose."""
    usual = [p.path for p in places if _last(p.path) in USUAL]
    return usual[0] if len(usual) == 1 else None


def _last(path: str) -> str:
    return re.sub(r"\[\d+\]$", "", path).rsplit(".", 1)[-1].lower()
