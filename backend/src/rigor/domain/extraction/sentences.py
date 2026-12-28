"""Divide un párrafo en frases y encuentra los fragmentos entre comillas."""

import re
from bisect import bisect_left
from collections.abc import Sequence
from itertools import islice, pairwise

from rigor.domain.extraction.text import fold, word_set
from rigor.domain.values import TextSpan

END = re.compile(r"[.!?…]+[»”\"’)\]]*")
CONTINUES = re.compile(r"\s+[\"«“¿¡(\[]*[^\W_a-zß-öø-ÿ]|\s+\\|\s*$")
QUOTED = re.compile(r"“([^“”]+)”|«([^«»]+)»|\"([^\"]+)\"")
ENCLOSED = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")
LAST_WORD = re.compile(r"([^\s(\[«“\"]+)\.$")
ABBREVIATIONS = word_set(
    "al p pp pág págs pag vol vols núm no nº n ed eds dr dra sr sra prof fig figs tab cap caps ej"
    " cf vs i.e e.g art arts aprox approx st lic ing coord trad ca c.f viz sec"
)
OPENING = frozenset("([\\⁰¹²³⁴⁵⁶⁷⁸⁹0123456789")
MIN_QUOTED_WORDS = 3
ADJACENT_GAP = re.compile(r"[\s.,;:]*")


def split_sentences(text: str, markers: Sequence[TextSpan] = ()) -> list[TextSpan]:
    """`markers`, en orden: los que siguen al punto pertenecen a la frase que cierran."""
    enclosed = [
        TextSpan(*match.span())
        for pattern in (QUOTED, ENCLOSED)
        for match in pattern.finditer(text)
    ]
    protected = sorted([*enclosed, *markers], key=lambda span: span.start)
    limits = [0]
    cursor = 0
    for match in END.finditer(text):
        end = match.end()
        while cursor < len(protected) and protected[cursor].end <= match.start():
            cursor += 1
        if end <= limits[-1] or _is_inside(end, protected, cursor):
            continue
        if _is_abbreviation(text, match):
            continue
        end = _include_markers(text, end, markers)
        if CONTINUES.match(text, end):
            limits.append(end)
    if limits[-1] < len(text):
        limits.append(len(text))
    spans = [_trimmed(text, start, end) for start, end in pairwise(limits)]
    return [span for span in spans if span is not None]


def find_quotation(
    text: str, sentence: TextSpan, marker: TextSpan, others: Sequence[TextSpan], *, has_page: bool
) -> str | None:
    """El fragmento entre comillas más próximo a la cita, si ninguna otra se interpone."""
    before: TextSpan | None = None
    after: TextSpan | None = None
    for match in QUOTED.finditer(text, sentence.start, sentence.end):
        quote = TextSpan(*match.span())
        words = len(match[0].split())
        if words < MIN_QUOTED_WORDS and not has_page:
            continue
        if quote.end <= marker.start:
            before = quote
        elif quote.start >= marker.end and after is None:
            after = quote
    adjacent = before and ADJACENT_GAP.fullmatch(text, before.end, marker.start)
    for nearest in (before, after) if adjacent else (after, before):
        if nearest and not _is_separated(nearest, marker, others):
            return text[nearest.start + 1 : nearest.end - 1].strip() or None
    return None


def _is_separated(quote: TextSpan, marker: TextSpan, others: Sequence[TextSpan]) -> bool:
    start, end = min(quote.end, marker.end), max(quote.start, marker.start)
    return any(start <= other.start and other.end <= end for other in others if other != marker)


def _is_inside(position: int, spans: Sequence[TextSpan], first: int) -> bool:
    for span in islice(spans, first, None):
        if span.start >= position:
            return False
        if position < span.end:
            return True
    return False


def _is_abbreviation(text: str, end: re.Match[str]) -> bool:
    period = end.start() + 1
    if re.match(r"[.!?…]{2}", end[0]):
        return False
    word = LAST_WORD.search(text, max(0, period - 20), period)
    if word is None:
        return False
    is_initial = len(word[1]) == 1 and word[1].isupper()
    return is_initial or fold(word[1]) in ABBREVIATIONS


def _include_markers(text: str, end: int, markers: Sequence[TextSpan]) -> int:
    first = bisect_left(markers, end, key=lambda marker: marker.start)
    for marker in islice(markers, first, None):
        if text[marker.start] not in OPENING or text[end : marker.start].strip():
            break
        after = marker.end + 1 if text[marker.end : marker.end + 1] == "." else marker.end
        if not CONTINUES.match(text, after):
            break
        end = after
    return end


def _trimmed(text: str, start: int, end: int) -> TextSpan | None:
    content = text[start:end]
    first = start + len(content) - len(content.lstrip())
    last = start + len(content.rstrip())
    return TextSpan(first, last) if last > first else None
