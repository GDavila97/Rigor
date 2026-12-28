"""Lee entradas de bibliografía escritas como texto: APA, IEEE, Vancouver y parecidas."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from rigor.domain.bibliography import ReferenceType
from rigor.domain.extraction.markers import DATED_YEAR, UPPER
from rigor.domain.extraction.model import DetectedReference
from rigor.domain.extraction.text import clean, fold

HEADINGS = {
    "referencias",
    "referencias bibliograficas",
    "lista de referencias",
    "bibliografia",
    "literatura citada",
    "fuentes consultadas",
    "obras citadas",
    "references",
    "reference list",
    "bibliography",
    "works cited",
    "literature cited",
}
# Una entrada real ocupa unas líneas. Lo que pase de aquí solo se conserva como texto original.
MAX_ENTRY_LENGTH = 3_000
HEADING_NUMBER = re.compile(r"^(?:\d+|[ivx]+)\s+")
LABEL = re.compile(r"^\s*(?:\[(\d{1,3})\]|(\d{1,3})[.)])\s*(?=\D)")
DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>{}]+", re.IGNORECASE)
URL = re.compile(r"https?://[^\s<>\"]+", re.IGNORECASE)
LOCATION = re.compile(
    r"(?:https?://(?:dx\.)?doi\.org/|\bdoi:?\s*)?10\.\d{4,9}/\S+|https?://\S+"
    r"|\b(?:Disponible en|Recuperado de|Retrieved from|Available(?: at)?|\[Online\])\s*:?",
    re.IGNORECASE,
)
YEAR_IN_PARENTHESES = re.compile(rf"\(({DATED_YEAR})(?:,[^)]*)?\)")
ANY_YEAR = re.compile(rf"(?<![\w/.-])({DATED_YEAR})(?![\w/-])")
QUOTED_TITLE = re.compile(r"[“\"«]([^”\"»]{8,}?)[,.]?[”\"»]")
VOLUME_AND_PAGES = re.compile(
    r"(?P<volume>\d{1,4})\s*(?:\(\s*[\w–-]+\s*\))?\s*[,:]\s*(?P<pages>[A-Za-z]?\d+(?:\s*[–-]\s*\w+)?)"
)
LABELLED_VOLUME = re.compile(r"\bvol\.?\s*(\d+)", re.IGNORECASE)
LABELLED_PAGES = re.compile(
    r"\b(?:pp?|págs?|art\. no)\.?\s*(\w?\d+(?:\s*[–-]\s*\w?\d+)?)", re.IGNORECASE
)
INITIALS = rf"(?:{UPPER}\.(?:\s?-?\s?{UPPER}\.)*)"
INVERTED_AUTHOR = re.compile(rf"([^,;&]+?),\s*({INITIALS})")
DIRECT_AUTHOR = re.compile(rf"^({INITIALS})\s+(.+)$")
COMPACT_AUTHOR = re.compile(rf"^(.+?)\s+({UPPER}{{1,3}})$")
AUTHOR_LIST_SEPARATOR = re.compile(r"\s*[,;]\s*(?:(?:and|y|&)\s+)?|\s+(?:and|y|e|&)\s+")
ET_AL = re.compile(r",?\s*\bet al\.?$")
FIRST_SENTENCE = re.compile(rf"(.+?[^.\s{{]{{2}}[.?!])(?:\s+(?={UPPER}|\d)|$)")
TYPE_WORDS = (
    (ReferenceType.THESIS, ("tesis", "thesis", "dissertation")),
    (ReferenceType.CHAPTER, ("eds", "coords")),
    (ReferenceType.REPORT, ("reporte", "informe", "report", "working paper")),
    (ReferenceType.DATASET, ("dataset", "conjunto de datos", "data set")),
    (ReferenceType.SOFTWARE, ("software", "computer program")),
)


@dataclass(frozen=True, slots=True)
class _Split:
    authors: str
    title: str | None
    venue: str


def is_bibliography_heading(text: str) -> bool:
    return HEADING_NUMBER.sub("", fold(text)) in HEADINGS


def read_entries(texts: Sequence[str]) -> list[DetectedReference]:
    labels = [LABEL.match(text) for text in texts]
    # Un «2021.» suelto al inicio no hace numerada a la lista.
    numbered = has_labels(texts)
    references = []
    for position, (text, label) in enumerate(zip(texts, labels, strict=True), start=1):
        if numbered and label:
            number = int(label[1] or label[2])
            references.append(read_entry(text, text[label.end() :], number))
        else:
            references.append(read_entry(text, text, position))
    return references


def has_labels(texts: Sequence[str]) -> bool:
    return sum(LABEL.match(text) is not None for text in texts) * 2 > len(texts)


def read_entry(original: str, text: str, number: int | None = None) -> DetectedReference:
    text = text[:MAX_ENTRY_LENGTH]
    doi = find_doi(text)
    url = URL.search(text)
    body = clean(LOCATION.sub(" ", text))
    year_match = YEAR_IN_PARENTHESES.search(body) or _last_year(body)
    split = _split(body, year_match)
    volume, pages = _volume_and_pages(split.venue)
    return DetectedReference(
        key=str(number),
        original_text=clean(original),
        number=number,
        title=split.title,
        authors=split_authors(split.authors),
        year=int(year_match[1][:4]) if year_match else None,
        year_suffix=year_match[1][4:] if year_match else "",
        venue=_venue_name(split.venue),
        volume=volume,
        pages=pages,
        doi=doi,
        url=None if url is None or doi else url[0].rstrip(".,;)"),
        type=_guess_type(body, volume, has_url=url is not None and doi is None),
    )


def find_doi(text: str) -> str | None:
    match = DOI.search(text)
    if match is None:
        return None
    doi = match[0].rstrip(".,;:'”»")
    # Un paréntesis final solo es parte del DOI si se abrió dentro de él.
    while doi.endswith((")", "]")) and doi.count("(") + doi.count("[") < doi.count(")") + doi.count(
        "]"
    ):
        doi = doi[:-1].rstrip(".,;")
    return doi.lower()


def split_authors(text: str) -> tuple[str, ...]:
    """Devuelve cada autor como «Apellido, Iniciales»; una institución queda tal cual."""
    text = ET_AL.sub("", clean(text).rstrip(" ,;(")).strip()
    if not text:
        return ()
    inverted = INVERTED_AUTHOR.findall(text)
    if inverted:
        return tuple(
            f"{re.sub(r'^(?:and|y|e)\s+', '', surname.strip())}, {initials}"
            for surname, initials in inverted
        )
    authors = []
    for part in AUTHOR_LIST_SEPARATOR.split(text.rstrip(".")):
        if direct := DIRECT_AUTHOR.match(part):
            authors.append(f"{direct[2]}, {direct[1]}")
        elif compact := COMPACT_AUTHOR.match(part):
            authors.append(f"{compact[1]}, {'. '.join(compact[2])}.")
        elif part:
            authors.append(part)
    # Sin una sola inicial reconocible, el texto es el nombre de una institución.
    return tuple(authors) if any("," in author for author in authors) else (text.rstrip("."),)


def _last_year(body: str) -> re.Match[str] | None:
    matches = list(ANY_YEAR.finditer(body))
    return matches[-1] if matches else None


def _split(body: str, year: re.Match[str] | None) -> _Split:
    if quoted := QUOTED_TITLE.search(body):
        authors = YEAR_IN_PARENTHESES.sub("", body[: quoted.start()])
        return _Split(authors.rstrip(" .,"), quoted[1].strip(" .,"), body[quoted.end() :])
    if year and year[0].startswith("("):
        title, venue = _first_sentence(body[year.end() :].lstrip(" .,:"))
        return _Split(body[: year.start()], title, venue)
    first = re.match(rf"(.+?(?:\s{UPPER}{{1,3}}|et al|[^\W\d_]{{4,}}))\.\s+(.+)", body)
    if first is None:
        return _Split("", None, body)
    title, venue = _first_sentence(first[2])
    return _Split(first[1], title, venue)


def _first_sentence(text: str) -> tuple[str | None, str]:
    match = FIRST_SENTENCE.match(text)
    if match is None:
        return clean(text) or None, ""
    return match[1].rstrip(".").strip(), text[match.end() :]


def _venue_name(text: str) -> str | None:
    name = re.split(r",|;|\bvol\b|\(|\d", text.strip(" .,;"), maxsplit=1, flags=re.IGNORECASE)[0]
    return name.strip(" .,:") or None


def _volume_and_pages(venue: str) -> tuple[str | None, str | None]:
    volume = LABELLED_VOLUME.search(venue)
    pages = LABELLED_PAGES.search(venue)
    if volume or pages:
        return volume[1] if volume else None, _plain_range(pages[1]) if pages else None
    combined = VOLUME_AND_PAGES.search(venue)
    return (combined["volume"], _plain_range(combined["pages"])) if combined else (None, None)


def _plain_range(pages: str) -> str:
    return re.sub(r"\s*[–-]\s*", "-", pages)


def _guess_type(body: str, volume: str | None, *, has_url: bool) -> ReferenceType:
    words = f" {fold(body)} "
    for reference_type, hints in TYPE_WORDS:
        if any(f" {hint} " in words for hint in hints):
            return reference_type
    if volume:
        return ReferenceType.ARTICLE
    return ReferenceType.WEB if has_url else ReferenceType.OTHER
