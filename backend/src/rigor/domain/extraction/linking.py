"""Enlaza cada obra citada con su entrada de la bibliografía. Ante la duda, no elige."""

from collections import defaultdict
from collections.abc import Sequence

from rigor.domain.extraction.markers import AuthorYearWork, CitedWork, NumberedWork
from rigor.domain.extraction.model import DetectedLink, DetectedReference
from rigor.domain.extraction.text import fold

EXACT = 1.0
CERTAIN = 0.95
PROBABLE = 0.7
DOUBTFUL = 0.4


class ReferenceIndex:
    def __init__(self, references: Sequence[DetectedReference]) -> None:
        self._keys = {reference.key for reference in references}
        self._by_number = {
            reference.number: reference for reference in references if reference.number is not None
        }
        self._by_surname: defaultdict[str, list[DetectedReference]] = defaultdict(list)
        self._by_acronym: defaultdict[str, list[DetectedReference]] = defaultdict(list)
        for reference in references:
            if reference.authors:
                name = surname(reference.authors[0])
                self._by_surname[name.partition(" ")[0]].append(reference)
                if acronym := _acronym(reference.authors[0]):
                    self._by_acronym[acronym].append(reference)

    def has_key(self, key: str) -> bool:
        return key in self._keys

    def link(self, work: CitedWork) -> DetectedLink | None:
        if isinstance(work, NumberedWork):
            reference = self._by_number.get(work.number)
            return DetectedLink(reference.key, CERTAIN) if reference else None
        return self._link_author_year(work)

    def _link_author_year(self, work: AuthorYearWork) -> DetectedLink | None:
        candidates = self._same_author(work)
        same_year = [reference for reference in candidates if reference.year == work.year]
        if not same_year:
            return self._link_other_year(work, candidates)
        fitting = [reference for reference in same_year if _authors_fit(work, reference)]
        confidence = CERTAIN if fitting else DOUBTFUL
        options = fitting or same_year
        suffixes = {reference.year_suffix for reference in options}
        if work.suffix and suffixes != {""}:
            options = [option for option in options if option.year_suffix == work.suffix]
        elif work.suffix and len(options) > 1:
            # La bibliografía no trae letras: APA las asigna por orden alfabético del título.
            options = sorted(options, key=lambda option: fold(option.title or ""))
            position = ord(work.suffix) - ord("a")
            options = options[position : position + 1]
            confidence = min(confidence, PROBABLE)
        elif work.suffix or (suffixes != {""} and len(options) == 1):
            confidence = min(confidence, PROBABLE)
        return DetectedLink(options[0].key, confidence) if len(options) == 1 else None

    def _same_author(self, work: AuthorYearWork) -> list[DetectedReference]:
        cited = fold(work.authors[0])
        found = [
            reference
            for reference in self._by_surname[cited.partition(" ")[0]]
            if _same_surname(cited, surname(reference.authors[0]))
        ]
        return found or self._by_acronym.get(work.author_text, [])

    def _link_other_year(
        self, work: AuthorYearWork, candidates: Sequence[DetectedReference]
    ) -> DetectedLink | None:
        close = [
            reference
            for reference in candidates
            if reference.year is None
            or (work.year is not None and abs(reference.year - work.year) == 1)
        ]
        if len(candidates) == 1 and close and _authors_fit(work, close[0]):
            return DetectedLink(close[0].key, DOUBTFUL)
        return None


def reference_name(authors: Sequence[str], year: int | None, suffix: str = "") -> str:
    """Clave legible, como «moreno2021a»."""
    author = surname(authors[0]).replace(" ", "") if authors else ""
    return f"{author or 'ref'}{year or ''}{suffix}"


def surname(author: str) -> str:
    """El apellido de «Apellido, Nombre»; una institución se compara completa."""
    return fold(author.partition(",")[0])


def _same_surname(cited: str, listed: str) -> bool:
    """«Oliván» y «Oliván Blázquez» son la misma persona; «García» y «Garcíadiego», no."""
    shorter, longer = sorted((cited.split(), listed.split()), key=len)
    return longer[: len(shorter)] == shorter


def _authors_fit(work: AuthorYearWork, reference: DetectedReference) -> bool:
    listed = [surname(author) for author in reference.authors]
    if work.author_text == _acronym(reference.authors[0]) or [fold(work.author_text)] == listed:
        return True
    if work.has_more_authors:
        return len(listed) > len(work.authors)
    if len(work.authors) == 1:
        return len(listed) == 1
    cited = [fold(author) for author in work.authors]
    return len(cited) == len(listed) and all(map(_same_surname, cited, listed))


def _acronym(author: str) -> str | None:
    words = author.split()
    if "," in author or len(words) < 3:
        return None
    return "".join(word[0] for word in words if word[0].isupper())
