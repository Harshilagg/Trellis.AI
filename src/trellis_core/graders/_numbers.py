"""Read the figures in a text: amounts, percentages, dates and times, however they are written.

₹1,50,000, 1.5 lakh, "one lakh fifty thousand" and १,५०,००० are the same figure. 10% and 10 are not.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal, InvalidOperation
from itertools import pairwise

# ---------------------------------------------------------------- what was read


@dataclass(frozen=True)
class Meaning:
    """One way to read a figure."""

    kind: str  # number, percent, date or time
    value: Decimal = Decimal(0)
    day: tuple[int | None, int, int | None] = (None, 0, None)  # year, month, day
    currency: str = ""


@dataclass(frozen=True)
class Figure:
    """A figure as written, with every meaning it may have."""

    text: str
    meanings: tuple[Meaning, ...]


def found_in(figure: Figure, sources: Sequence[Figure]) -> bool:
    """Whether a source has this figure, in any of its meanings."""
    known = [m for s in sources for m in s.meanings]
    known += [Meaning("number", Decimal(m.day[0])) for m in known if m.kind == "date" and m.day[0]]
    years = {m.day[0] for m in known if m.kind == "date"}
    years |= {int(m.value) for m in known if m.kind == "number" and m.value == int(m.value)}
    return any(_same(m, k, years) for m in figure.meanings for k in known)


def _same(said: Meaning, known: Meaning, years: set[int | None]) -> bool:
    if said.kind != known.kind:
        return False
    if said.kind != "date":
        other_money = said.currency and known.currency and said.currency != known.currency
        return said.value == known.value and not other_money
    (year, month, day), (known_year, known_month, known_day) = said.day, known.day
    if month != known_month or (day is not None and day != known_day):
        return False
    # "12 Feb" from the user becomes "12 Feb 2027": fine if that year is known at all
    return year is None or year == known_year or (known_year is None and year in years)


# ---------------------------------------------------------------- words


def _words(text: str) -> list[str]:
    return text.split()


_ENGLISH = _words(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen "
)
_TENS = _words("twenty thirty forty fifty sixty seventy eighty ninety")
_HINDI = _words(
    "शून्य एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह "
    "अठारह उन्नीस बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस "
    "इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस "
    "तैंतालीस चौवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन "
    "चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ "
    "अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर "
    "उनासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे "
    "इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे "
)
_HINGLISH = {
    "ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "chhah": 6, "cheh": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11,
    "barah": 12, "baarah": 12, "terah": 13, "chaudah": 14, "pandrah": 15, "solah": 16,
    "satrah": 17, "atharah": 18, "unnis": 19, "bees": 20, "pachees": 25, "pachis": 25,
    "tees": 30, "paintees": 35, "chalis": 40, "chaalis": 40, "paintalis": 45, "pachas": 50,
    "pachaas": 50, "pachpan": 55, "saath": 60, "sattar": 70, "pachattar": 75, "assi": 80,
    "nabbe": 90,
}  # fmt: skip
_OTHER_SPELLINGS = {
    "पाँच": 5, "छः": 6, "छ:": 6, "छे": 6, "पन्द्रह": 15, "अठ्ठाईस": 28, "अट्ठाइस": 28, "नब्बे": 90,
}  # fmt: skip
_HALVES = {
    "डेढ़": "1.5", "डेढ": "1.5", "dedh": "1.5", "ढाई": "2.5", "dhai": "2.5", "dhaai": "2.5",
}  # fmt: skip
_PLUS = {
    "साढ़े": "0.5", "साढे": "0.5", "sadhe": "0.5", "saadhe": "0.5", "सवा": "0.25", "sava": "0.25",
    "sawa": "0.25", "पौने": "-0.25", "paune": "-0.25",
}  # fmt: skip


def _nukta(text: str) -> str:
    """One spelling for letters with a dot below, which can be typed in two ways."""
    return text.replace("\u0921\u093c", "\u095c").replace("\u0922\u093c", "\u095d")


WORDS: dict[str, Decimal] = {w: Decimal(n) for n, w in enumerate(_ENGLISH)}
WORDS |= {w: Decimal(10 * n) for n, w in enumerate(_TENS, start=2)}
WORDS |= {_nukta(w): Decimal(n) for n, w in enumerate(_HINDI)}
WORDS |= {_nukta(w): Decimal(n) for w, n in (_HINGLISH | _OTHER_SPELLINGS).items()}
WORDS |= {_nukta(w): Decimal(n) for w, n in _HALVES.items()}
PLUS = {_nukta(w): Decimal(n) for w, n in _PLUS.items()}

_SCALES = {
    100: "hundred sau सौ",
    1_000: "thousand thousands hazaar hazar hajar हजार हज़ार k",
    100_000: "lakh lakhs lac lacs लाख l",
    1_000_000: "million millions mn",
    10_000_000: "crore crores cr करोड़ करोड karod",
    1_000_000_000: "billion billions bn",
}
SCALES = {_nukta(w): Decimal(n) for n, words in _SCALES.items() for w in words.split()}
ONLY_ATTACHED = {"k", "l"}  # "5L" is five lakh, "5 l" may be litres

PERCENT = set(_words("% percent percentage pct प्रतिशत फीसदी फ़ीसदी pratishat fisadi"))
CURRENCY = {
    "₹": "inr", "rs": "inr", "inr": "inr", "rupee": "inr", "rupees": "inr", "rupaye": "inr",
    "rupaya": "inr", "rupay": "inr", "रु": "inr", "रुपये": "inr", "रुपए": "inr", "रुपया": "inr",
    "रूपये": "inr", "/-": "inr", "$": "usd", "usd": "usd", "dollars": "usd", "€": "eur",
    "eur": "eur", "£": "gbp", "gbp": "gbp",
}  # fmt: skip
UNITS = set(
    _words(
        "day days hour hours minute minutes week weeks month months year years kg kgs km gb "
        "mb times working business calendar din ghante ghanta mahine mahina saal hafte minat "
        "दिन दिनों घंटे घंटा महीने महीना साल वर्ष हफ्ते हफ़्ते मिनट किलो बार "
    )
)
RANGE = {"-", "to", "se", "से", "till", "upto"}
AND = {"and", "aur", "और"}

_MONTHS = (
    "jan january जनवरी", "feb february फरवरी फ़रवरी", "mar march मार्च", "apr april अप्रैल",
    "may मई", "jun june जून", "jul july जुलाई", "aug august अगस्त", "sep sept september सितंबर सितम्बर",
    "oct october अक्टूबर अक्तूबर", "nov november नवंबर नवम्बर", "dec december दिसंबर दिसम्बर",
)  # fmt: skip
MONTHS = {_nukta(w): n for n, words in enumerate(_MONTHS, start=1) for w in words.split()}

# ---------------------------------------------------------------- dates and times

_NAMES = "|".join(sorted(MONTHS, key=len, reverse=True))
_MONTH = rf"(?P<mon>{_NAMES})(?![A-Za-z\u0900-\u097f])\.?"
_TH = "(?:st|nd|rd|th)?"
_DAY = r"(?<![\w.,/-])(?P<d>\d{1,2})" + _TH
_YEAR = r"(?P<y>(?:19|20)\d{2})(?!\d)"
_DATES = [
    re.compile(r"(?<!\d)(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})(?!\d)T?"),
    re.compile(r"(?<![\w.,/-])(?P<d>\d{1,2})([/.-])(?P<m>\d{1,2})\2(?P<y>\d{4}|\d{2})"
               r"(?![\w/-]|\.\d)"),
    re.compile(rf"{_DAY}\s*(?:-|to)\s*(?P<d2>\d{{1,2}}){_TH}\s+{_MONTH}(?:,?\s*{_YEAR})?", re.I),
    re.compile(rf"{_DAY}(?:\s+of)?[\s-]*{_MONTH}(?:,?[\s-]*{_YEAR})?", re.I),
    re.compile(rf"\b{_MONTH}\s+(?P<d>\d{{1,2}}){_TH}(?![\d%,]\d|\s*%|\d)(?:,?\s*{_YEAR})?", re.I),
    re.compile(rf"\b{_MONTH},?\s*{_YEAR}", re.I),
]  # fmt: skip
_TIME = re.compile(
    r"(?<![\d:.])(?:(?P<h>[01]?\d|2[0-3]):(?P<m>[0-5]\d)(?::[0-5]\d)?(?:\s*(?P<half>[ap])\.?m\b\.?)?"
    r"|(?P<h2>1[0-2]|0?\d)(?:\.(?P<m2>[0-5]\d))?\s*(?P<half2>[ap])\.?m\b\.?)(?![\d:])",
    re.I,
)


def _dates(match: re.Match[str]) -> list[Meaning]:
    got = match.groupdict()
    year = int(got["y"]) if got.get("y") else None
    if year is not None and year < 100:
        year += 2000
    month = MONTHS[got["mon"].lower()] if got.get("mon") else int(got["m"])
    days = [int(got[k]) for k in ("d", "d2") if got.get(k)]
    if not days:
        return [Meaning("date", day=(year, month, None))]
    if month > 12 >= days[0]:  # can only be month/day
        month, days = days[0], [month]
    try:
        for d in days:
            date(year or 2024, month, d)  # 2024 has a 29 February
    except ValueError:
        return []
    return [Meaning("date", day=(year, month, d)) for d in days]


def _time(match: re.Match[str]) -> list[Meaning]:
    got = match.groupdict()
    hour, minute = int(got["h"] or got["h2"]), int(got["m"] or got["m2"] or 0)
    half = (got["half"] or got["half2"] or "").lower()
    if half:
        hour = hour % 12 + (12 if half == "p" else 0)
    return [Meaning("time", Decimal(hour * 60 + minute))]


# ---------------------------------------------------------------- numbers

_LIST_NUMBER = re.compile(
    r"(?m)^[ \t]*(?:[-*•>#]+[ \t]*)?(?:\(?\d{1,2}[.)](?=\s)|\(\d{1,2}\)"
    r"|(?:step|point|चरण)\s+\d{1,2}\b)"
    r"|\(\d{1,2}\)|\[\d{1,2}\]", re.I
)  # fmt: skip
_TOKEN = re.compile(
    r"(?P<code>[^\W\d_]+[-#_]?\d[\w]*(?:-\w+)*|\d+[A-Za-z]+\d\w*|#\d+|\d+(?:\.\d+){2,}|_+\w+)"
    r"|(?P<number>\d{1,3}(?:,\d{2,3})*,\d{3}(?!\d|,\d)(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"|(?P<word>[A-Za-z\u0900-\u097f\u200d]+:?(?<![:])|[A-Za-z\u0900-\u097f]+)"
    r"|(?P<mark>/-|[^\w\s])"
)
_MONEY_THEN_DIGIT = re.compile(r"(?i)(?<![A-Za-z])(rs|inr|usd)\.?\s*(?=\d)|(रु)\.?\s*(?=\d)")
# "2 500" with a space that doesn't break, which some models write for 2,500
_THIN_THOUSANDS = re.compile(r"(?<=\d)[\u00a0\u202f\u2009](?=\d{3}(?!\d))")
_DEVANAGARI = {ord("०") + n: str(n) for n in range(10)}
_PLAIN = {
    **_DEVANAGARI,
    **dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212"), "-"),
    **dict.fromkeys(map(ord, "\u00a0\u202f\u2009"), " "),
}


@dataclass(frozen=True)
class _Token:
    kind: str
    text: str
    start: int
    end: int

    @property
    def low(self) -> str:
        return self.text.lower()


@dataclass
class _Number:
    """A number while it is read, before its range is known."""

    start: int
    end: int
    base: Decimal  # without its scale, as in the 10 of "10 lakh"
    value: Decimal
    scale: Decimal = Decimal(1)
    percent: bool = False
    currency: str = ""
    own_money: bool = False
    in_words: bool = False
    hinglish: bool = False  # "saath" is 60, and also "with"
    has_unit: bool = False
    first: int = 0  # tokens it covers
    last: int = 0
    extra: list[Decimal] = field(default_factory=list)


def _sign(match: re.Match[str]) -> str:
    return ("$" if match[0].lower().startswith("usd") else "₹").rjust(len(match[0]))


def figures(text: str) -> list[Figure]:
    """Every figure in a text, in order. List numbers and names such as COVID-19 are left out."""
    text = _THIN_THOUSANDS.sub("", text.replace("**", ""))
    text = _nukta(text.translate(_PLAIN))
    text = _LIST_NUMBER.sub(lambda m: " " * len(m[0]), text)
    out: list[tuple[int, Figure]] = []

    def take(pattern: re.Pattern[str], read: Callable[[re.Match[str]], list[Meaning]]) -> None:
        nonlocal text
        for match in list(pattern.finditer(text)):
            meanings = read(match)
            for m in meanings:
                out.append((match.start(), Figure(match[0].strip(" T"), (m,))))
            if meanings:
                blank = " " * (match.end() - match.start() - 1) + ";"  # nothing joins across it
                text = text[: match.start()] + blank + text[match.end() :]

    for pattern in _DATES:
        take(pattern, _dates)
    take(_TIME, _time)
    text = _MONEY_THEN_DIGIT.sub(_sign, text)
    out += [(n.start, _figure(n, text)) for n in _numbers(text)]
    return [f for _, f in sorted(out, key=lambda pair: pair[0])]


def _numbers(text: str) -> list[_Number]:
    tokens = [_Token(m.lastgroup or "", m[0], m.start(), m.end()) for m in _TOKEN.finditer(text)]
    found: list[_Number] = []
    i = 0
    while i < len(tokens):
        number = _read(tokens, i)
        if number is None:
            i += 1
            continue
        _look_around(tokens, number)
        found.append(number)
        i = number.last + 1
    _ranges(tokens, found)
    return [n for n in found if _is_figure(n)]


def _word(tokens: Sequence[_Token], i: int) -> str:
    return tokens[i].low if 0 <= i < len(tokens) else ""


def _value(tokens: Sequence[_Token], i: int) -> tuple[Decimal, int] | None:
    """The plain number at i, and the next position: 25, "twenty five", "साढ़े तीन"."""
    if i >= len(tokens):
        return None
    token = tokens[i]
    if token.kind == "number":
        return Decimal(token.text.replace(",", "")), i + 1
    if token.kind != "word":
        return None
    if token.low in PLUS:
        after = _value(tokens, i + 1)
        if after is None and _word(tokens, i + 1) in SCALES:  # "सवा लाख" is 1.25 lakh
            after = (Decimal(1), i + 1)
        return (after[0] + PLUS[token.low], after[1]) if after else None
    value = WORDS.get(token.low)
    if value is None:
        return None
    if token.low == "do" and _word(tokens, i + 1) not in SCALES.keys() | UNITS | CURRENCY.keys():
        return None  # the English verb
    i += 1
    if 20 <= value < 100 and value % 10 == 0:
        j = i + 1 if _word(tokens, i) == "-" else i
        unit = WORDS.get(_word(tokens, j))
        if unit is not None and 1 <= unit <= 9 and unit == int(unit):
            return value + unit, j + 1
    return value, i


def _scale(tokens: Sequence[_Token], i: int) -> tuple[Decimal, int]:
    """The scale at i: 1 if there is none, and "lakh crore" as one."""
    scale = Decimal(1)
    while i < len(tokens) and tokens[i].low in SCALES:
        attached = i > 0 and tokens[i - 1].end == tokens[i].start
        if tokens[i].low in ONLY_ATTACHED and not attached:
            break
        scale *= SCALES[tokens[i].low]
        i += 1
    return scale, i


def _read(tokens: Sequence[_Token], i: int) -> _Number | None:
    """A whole number at i, such as "one lakh fifty thousand" or "2 crore 5 lakh"."""
    start = i
    if _word(tokens, i) in ("a", "an") and _word(tokens, i + 1) in SCALES:
        got: tuple[Decimal, int] | None = (Decimal(1), i + 1)
    else:
        got = _value(tokens, i)
    if got is None:
        return None
    in_words = tokens[start].kind == "word"
    base, i = got
    scale, i = _scale(tokens, i)
    total, smallest = base * scale, scale
    while smallest > 1:
        j = i + 1 if _word(tokens, i) in AND else i
        more = _value(tokens, j)
        if more is None:
            break
        part, after = more
        part_scale, after = _scale(tokens, after)
        digits_alone = tokens[j].kind == "number" and part_scale == 1
        if part_scale >= smallest or part * part_scale >= smallest or digits_alone:
            break
        total += part * part_scale
        smallest, i = part_scale, after
        base, scale = total, Decimal(1)  # its parts have their own scales
    return _Number(
        start=tokens[start].start, end=tokens[i - 1].end, base=base, value=total,
        scale=scale, in_words=in_words, first=start, last=i - 1,
        hinglish=tokens[start].low in _HINGLISH,
    )  # fmt: skip


def _look_around(tokens: Sequence[_Token], n: _Number) -> None:
    """Currency before or after it, percent, and units."""
    before, i = _word(tokens, n.first - 1), n.last + 1
    after = _word(tokens, i)
    if before == "." and _word(tokens, n.first - 2) in CURRENCY:
        before = _word(tokens, n.first - 2)
    if after == "per" and _word(tokens, i + 1) == "cent":
        n.percent, n.last, n.end = True, i + 1, tokens[i + 1].end
    elif after in PERCENT:
        n.percent, n.last, n.end = True, i, tokens[i].end
    elif before in CURRENCY:
        n.currency, n.own_money, n.start = CURRENCY[before], True, tokens[n.first - 1].start
    elif after in CURRENCY and after not in ("$", "₹", "€", "£"):
        n.currency, n.own_money, n.last, n.end = CURRENCY[after], True, i, tokens[i].end
    n.has_unit = _word(tokens, n.last + 1) in UNITS


def _ranges(tokens: Sequence[_Token], found: Sequence[_Number]) -> None:
    """In "5-10 lakh" the 5 is 5 lakh. In "₹500 to ₹2 lakh" the 500 is ₹500."""
    for a, b in pairwise(found):
        first = b.first - (1 if b.own_money and tokens[b.first - 1].low in CURRENCY else 0)
        between = [t.low for t in tokens[a.last + 1 : first] if t.low != "."]
        paired = len(between) == 1 and (
            between[0] in RANGE
            or (between[0] in AND | {"or", "ya", "या"} and _between(tokens, a.first))
        )
        if not paired:
            continue
        if b.percent and not a.percent and not a.own_money:
            a.percent = True
        settled = a.scale != 1 or a.value != a.base or _word(tokens, a.last) in CURRENCY
        both_money = a.own_money and b.own_money
        if b.scale != 1 and not settled:
            if a.base < b.base and not both_money:
                a.value = a.base * b.scale
            elif a.base < b.base or not both_money:  # "500 to 2 lakh", "₹5 to ₹10 lakh": either
                a.extra.append(a.base * b.scale)
        if a.in_words and (b.has_unit or b.own_money or b.scale != 1):
            a.has_unit = True


def _between(tokens: Sequence[_Token], first: int) -> bool:
    return any(_word(tokens, first - k) == "between" for k in (1, 2, 3))


def _is_figure(n: _Number) -> bool:
    """A lone word such as "one of our agents" is not a figure."""
    if not n.in_words or n.percent or n.own_money or n.scale != 1 or n.value != n.base:
        return True
    return n.has_unit or (n.value > 20 and not n.hinglish)


def _figure(n: _Number, text: str) -> Figure:
    kind = "percent" if n.percent else "number"
    first = Meaning(kind, n.value, currency=n.currency)
    others = [replace(first, value=v) for v in n.extra]
    return Figure(" ".join(text[n.start : n.end].split()), (first, *others))


def amount(value: object) -> Decimal | None:
    """A tool's value as a number, or None if it isn't one: 5000, "5,000" and "₹5,000"."""
    if isinstance(value, bool) or not isinstance(value, int | float | str | Decimal):
        return None
    text = str(value).strip()
    try:
        number = Decimal(text.replace(",", ""))
    except InvalidOperation:
        found = figures(text)
        whole = len(found) == 1 and len(found[0].meanings) == 1
        whole = whole and found[0].text.replace(" ", "") == _tidy(text)
        if not whole or found[0].meanings[0].kind != "number":
            return None
        return found[0].meanings[0].value
    return number if number.is_finite() else None


def _tidy(text: str) -> str:
    text = _MONEY_THEN_DIGIT.sub(_sign, _nukta(text.translate(_PLAIN)))
    return text.replace(" ", "").removesuffix("/-")
