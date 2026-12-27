"""Pure text helpers used for verification: normalisation, numbers, quotes, near-duplicates."""

from __future__ import annotations

import re
import unicodedata

_WS = re.compile(r"\s+")
_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})
_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
_WORD = re.compile(r"\w+", re.UNICODE)


def normalise_ws(text: str) -> str:
    """Collapse all whitespace to single spaces and strip the ends."""
    return _WS.sub(" ", text).strip()


def normalise_for_match(text: str) -> str:
    """Normalise whitespace, Unicode form and typographic quotes/dashes (for quote matching)."""
    return normalise_ws(unicodedata.normalize("NFKC", text).translate(_QUOTES))


def quote_in(quote: str, text: str) -> bool:
    """True if the quote appears verbatim in the text, ignoring whitespace and quote styles."""
    needle = normalise_for_match(quote)
    return bool(needle) and needle in normalise_for_match(text)


def word_count(text: str) -> int:
    """Number of words (Unicode-aware)."""
    return len(_WORD.findall(text))


def numbers_in(text: str) -> set[str]:
    """Numbers in the text, canonicalised: '1,00,000' and '100000' both become '100000'."""
    found: set[str] = set()
    for raw in _NUMBER.findall(unicodedata.normalize("NFKC", text)):
        number = raw.replace(",", "").rstrip(".")
        if "." in number:
            number = number.rstrip("0").rstrip(".")
        found.add(number)
    return found


def shingles(text: str, size: int = 3) -> set[tuple[str, ...]]:
    """Word n-grams of the lower-cased text (whole text if shorter than size)."""
    words = [w.lower() for w in _WORD.findall(text)]
    if len(words) < size:
        return {tuple(words)} if words else set()
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}


def similarity(a: str, b: str) -> float:
    """Jaccard similarity of word 3-shingles, 0..1. Used to flag near-duplicate questions."""
    sa, sb = shingles(a), shingles(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


_SENTENCE_END = re.compile(r"[.!?।](?:\s|$)")
# OCR debris seen in scanned PDFs: stray marks, broken words like 'Ilyou', lone glyphs.
_OCR_JUNK = re.compile(
    r"(?:^|\s)(?:_J|~+|[^\w\s₹%()/,.;:'\"-]{1,2}|[b-hj-zB-HJ-Z])(?=\s|$)|\bIl[a-z]"
)


def sentence_count(text: str) -> int:
    """Rough sentence count (abbreviations like 'No.' may over-count slightly)."""
    return max(1, len(_SENTENCE_END.findall(normalise_ws(text) + " ")))


def looks_clean(text: str) -> bool:
    """False if the text carries typical OCR debris (for quotes from scanned sources)."""
    return not _OCR_JUNK.search(normalise_ws(text))
