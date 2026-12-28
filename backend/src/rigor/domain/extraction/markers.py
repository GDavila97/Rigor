"""Reconoce en el texto las marcas de cita: autor-año, numéricas y en superíndice."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from rigor.domain.citations import CitationStyle
from rigor.domain.extraction.text import fold, word_set
from rigor.domain.values import TextSpan

MAX_RANGE = 100
MAX_AUTHORS_LENGTH = 200
MAX_GROUP_LENGTH = 600

UPPER = r"[^\W\d_a-zß-öø-ÿ]"
WORD = rf"{UPPER}[^\W\d_]*(?:['’‐-][^\W\d_]+)*"
PARTICLE = r"(?:de|del|la|las|los|da|do|dos|das|di|della|van|von|der|den|el|al|bin|ibn|ter|ten)"
NAME = rf"(?:{PARTICLE}\s+)*{WORD}(?:\s+(?:{PARTICLE}\s+){{0,2}}{WORD}){{0,5}}"
AND = r"(?:y|e|and|&|und|et)"
ET_AL = r"(?:et\s+al\.?|y\s+otr[oa]s|y\s+cols?\.|y\s+colaboradores|and\s+(?:others|colleagues))"
INITIALS = rf"(?:(?:{UPPER}\.[\s-]*)+)?"
AUTHORS = (
    rf"{INITIALS}{NAME}(?:\s*,\s*{INITIALS}{NAME})*"
    rf"(?:\s*,?\s+{AND}\s+{INITIALS}{NAME})?(?:\s*,?\s+{ET_AL})?"
)
DATED_YEAR = r"(?:1[5-9]|20)\d{2}[a-z]?"
UNDATED = r"(?:s\.\s?f\.|n\.\s?d\.|en prensa|in press)(?:-[a-z])?"
YEAR = rf"(?:{DATED_YEAR}|{UNDATED})(?![\w/])"
YEARS = rf"{YEAR}(?:\s*(?:,|y|and|&)\s*(?:{YEAR}|[a-xz]\b(?!\.)))*"
PAGES = r"(?:[A-Za-z]?\d+(?:\s*[–—-]\s*[A-Za-z]?\d+)?|[ivxlc]+\b)"
PAGE_LABEL = r"(?:pp?|págs?|pag|páginas?|pages?)\b\.?"

AUTHORS_AT_END = re.compile(rf"(?<!\w)(?P<authors>{AUTHORS})\s*,?\s*$")
# Dentro de la frase, una coma solo separa autores si la lista termina en «y».
NARRATIVE_AUTHORS = re.compile(
    rf"(?<!\w)(?P<authors>{INITIALS}{NAME}"
    rf"(?:(?:\s*,\s*{INITIALS}{NAME})*\s*,?\s+{AND}\s+{INITIALS}{NAME})?"
    rf"(?:\s*,?\s+{ET_AL})?)(?:['’]s)?\s*$"
)
GROUP_WITH_YEAR = re.compile(rf"[(\[](?P<content>[^()\[\]]{{0,{MAX_GROUP_LENGTH}}})[)\]]")
YEARS_IN_SEGMENT = re.compile(rf"(?<![\w/–-])(?P<years>{YEARS})")
AFTER_YEARS = re.compile(r"\s*(?:$|[,:.])")
SEGMENT_SEPARATOR = re.compile(r";|\b(?:citad[oa] (?:en|por)|(?:as )?cited in)\b")
SINGLE_YEAR = re.compile(
    rf"(?P<undated>{UNDATED})|(?P<year>\d{{4}})(?P<suffix>[a-z]?)|\b(?P<more>[a-xz])\b"
)
AUTHOR_SEPARATOR = re.compile(rf"\s*,\s*(?:{AND}\s+)?|\s+{AND}\s+")
CITED_PAGE = re.compile(rf"(?:\b{PAGE_LABEL}|(?<=\d):|(?<=\d[a-z]):)\s*(?P<pages>{PAGES})")

NUMBERS = r"\d{1,3}(?:\s*[,;–—-]\s*\d{1,3})*"
BRACKETED = rf"\[\s*{NUMBERS}(?:\s*,\s*{PAGE_LABEL}\s*{PAGES})?\s*\]"
BRACKETED_NUMBERS = re.compile(rf"{BRACKETED}(?:\s*[,;–—-]?\s*{BRACKETED})*")
PARENTHESISED_NUMBERS = re.compile(rf"\(\s*{NUMBERS}\s*\)")
NUMBER_TOKEN = re.compile(r"(?P<number>\d+)|(?P<dash>[–—-])")
SUPERSCRIPT_DIGITS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻˒", "0123456789-,")
UNICODE_SUPERSCRIPT = re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+(?:[,˒⁻–-]\s?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)*")
SUPERSCRIPT_NUMBERS = re.compile(rf"{NUMBERS}[,;]?")
UNIT_BEFORE = re.compile(r"(?:(?<!\d)\d{1,3}|(?<![^\W\d_])(?:[munpckdh]?m|k?g|s|h|ha|l))$")

PREFIX_WORDS = 6
LEADING_WORDS = word_set(
    "Según Para Como En Por El La Los Las Un Una Desde Tanto Así Aunque Mientras Cuando Donde"
    " Sin Con De Al Del Ver Véase Véanse Si Pero También Tras Ante Sobre Entre Este Esta Estos"
    " Ambos According As In For By The While Both See Since Although When However Also Thus"
    " And But From With If After Following Cf Compare Both This These Similarly Then"
)
NOT_AUTHORS = word_set(
    "Enero Febrero Marzo Abril Mayo Junio Julio Agosto Septiembre Octubre Noviembre Diciembre"
    " January February March April May June July August September October November December"
    " Figura Tabla Cuadro Figure Table Capítulo Chapter Sección Section Ley Decreto"
)


@dataclass(frozen=True, slots=True)
class NumberedWork:
    number: int

    @property
    def label(self) -> str:
        return str(self.number)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthorYearWork:
    authors: tuple[str, ...]
    author_text: str
    has_more_authors: bool
    year: int | None
    suffix: str

    @property
    def label(self) -> str:
        return f"{self.author_text}, {self.year or 's. f.'}{self.suffix}"


type CitedWork = NumberedWork | AuthorYearWork


@dataclass(frozen=True, slots=True, kw_only=True)
class Marker:
    span: TextSpan
    style: CitationStyle
    works: tuple[CitedWork, ...]
    cited_page: str | None = None


@dataclass(frozen=True, slots=True)
class _Authors:
    names: tuple[str, ...]
    text: str
    has_more: bool


def find_author_year(text: str) -> list[Marker]:
    markers = []
    for group in GROUP_WITH_YEAR.finditer(text):
        content = group["content"]
        if not YEARS_IN_SEGMENT.search(content):
            continue
        preceding = NARRATIVE_AUTHORS.search(
            text, max(0, group.start() - MAX_AUTHORS_LENGTH), group.start()
        )
        starts_with_year = YEARS_IN_SEGMENT.match(content.lstrip())
        narrative = _read_authors(preceding["authors"]) if preceding and starts_with_year else None
        works = _read_group(content, narrative)
        if not works:
            continue
        start = group.start()
        if narrative and preceding:
            start = preceding.end("authors") - len(narrative.text)
        markers.append(
            Marker(
                span=TextSpan(start, group.end()),
                style=CitationStyle.AUTHOR_YEAR,
                works=tuple(works),
                cited_page=find_cited_page(content),
            )
        )
    return markers


def find_bracketed_numbers(text: str) -> list[Marker]:
    return list(_numeric(text, BRACKETED_NUMBERS))


def find_parenthesised_numbers(text: str) -> list[Marker]:
    return list(_numeric(text, PARENTHESISED_NUMBERS))


def find_superscripts(text: str, spans: Sequence[TextSpan]) -> list[Marker]:
    markers = []
    unicode_spans = [TextSpan(*match.span()) for match in UNICODE_SUPERSCRIPT.finditer(text)]
    for span in sorted([*_join_adjacent(text, spans), *unicode_spans], key=lambda item: item.start):
        content = text[span.start : span.end].translate(SUPERSCRIPT_DIGITS)
        numbers = read_numbers(content) if SUPERSCRIPT_NUMBERS.fullmatch(content) else ()
        # «m²» y «10³» son unidades y potencias, no citas.
        if not numbers or UNIT_BEFORE.search(text[: span.start]):
            continue
        end = span.end - (len(content) - len(content.rstrip(",;")))
        markers.append(
            Marker(
                span=TextSpan(span.start, end),
                style=CitationStyle.SUPERSCRIPT,
                works=tuple(NumberedWork(number) for number in numbers),
            )
        )
    return markers


def read_numbers(text: str) -> tuple[int, ...]:
    """«1, 3–5» es 1, 3, 4 y 5. Vacío si incluye el 0, que no numera ninguna referencia."""
    numbers: list[int] = []
    in_range = False
    for token in NUMBER_TOKEN.finditer(text):
        if token["dash"]:
            in_range = bool(numbers)
            continue
        number = int(token["number"])
        if number == 0:
            return ()
        if in_range and 0 < number - numbers[-1] <= MAX_RANGE:
            numbers.extend(range(numbers[-1] + 1, number))
        numbers.append(number)
        in_range = False
    return tuple(dict.fromkeys(numbers))


def find_cited_page(text: str) -> str | None:
    pages = [re.sub(r"\s*[–—-]\s*", "-", match["pages"]) for match in CITED_PAGE.finditer(text)]
    return "; ".join(pages) or None


def _numeric(text: str, pattern: re.Pattern[str]) -> Iterator[Marker]:
    for match in pattern.finditer(text):
        content = match[0]
        numbers = read_numbers(CITED_PAGE.sub("", content))
        if numbers:
            yield Marker(
                span=TextSpan(*match.span()),
                style=CitationStyle.NUMERIC,
                works=tuple(NumberedWork(number) for number in numbers),
                cited_page=find_cited_page(content),
            )


def _join_adjacent(text: str, spans: Sequence[TextSpan]) -> Iterator[TextSpan]:
    """Word reparte a veces un mismo superíndice en varios trozos."""
    current: TextSpan | None = None
    for span in sorted(spans, key=lambda item: item.start):
        if current and not text[current.end : span.start].strip():
            current = TextSpan(current.start, max(current.end, span.end))
            continue
        if current:
            yield current
        current = span
    if current:
        yield current


def _read_group(content: str, narrative: _Authors | None) -> list[AuthorYearWork]:
    works: list[AuthorYearWork] = []
    authors = narrative
    for segment in SEGMENT_SEPARATOR.split(content):
        for years in YEARS_IN_SEGMENT.finditer(segment):
            before = segment[: years.start()].strip()
            named = _read_segment_authors(before) if before else authors
            if named is not None and AFTER_YEARS.match(segment, years.end()):
                works.extend(_read_years(years["years"], named))
                authors = named
                break
    return works


def _read_segment_authors(before: str) -> _Authors | None:
    match = AUTHORS_AT_END.search(before[-MAX_AUTHORS_LENGTH:])
    if match is None:
        return None
    # Lo que quede antes solo puede ser una introducción breve, como «véase».
    prefix = before[-MAX_AUTHORS_LENGTH:][: match.start()]
    if re.search(rf"\d|{UPPER}", prefix) or len(prefix.split()) > PREFIX_WORDS:
        return None
    return _read_authors(match["authors"])


def _read_authors(text: str) -> _Authors | None:
    words = text.split()
    while words and fold(words[0]) in LEADING_WORDS:
        words.pop(0)
    text = " ".join(words)
    named = re.sub(rf"\s*,?\s+{ET_AL}$", "", text)
    names = tuple(
        re.sub(rf"^{INITIALS}|['’]s$", "", name)
        for name in AUTHOR_SEPARATOR.split(named)
        if name.strip()
    )
    if not names or not re.match(rf"(?:{PARTICLE}\s+)*{UPPER}", text):
        return None
    if fold(names[0].split()[0]) in NOT_AUTHORS:
        return None
    return _Authors(names, text, has_more=named != text)


def _read_years(text: str, authors: _Authors) -> Iterator[AuthorYearWork]:
    last_year: int | None = None
    for match in SINGLE_YEAR.finditer(text):
        if match["more"] and last_year is None:
            continue
        if match["year"]:
            last_year = int(match["year"])
        suffix = match["suffix"] or match["more"] or ""
        if match["undated"]:
            last_year = None
            suffix = match["undated"].partition("-")[2]
        yield AuthorYearWork(
            authors=authors.names,
            author_text=re.sub(r"['’]s$", "", authors.text),
            has_more_authors=authors.has_more,
            year=last_year,
            suffix=suffix,
        )
