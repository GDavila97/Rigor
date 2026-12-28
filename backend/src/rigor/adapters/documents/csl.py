"""Referencias en CSL-JSON, el formato que Zotero y Mendeley incrustan en un DOCX."""

from collections.abc import Mapping

from rigor.domain.bibliography import ReferenceDataSource, ReferenceType
from rigor.domain.extraction.entries import find_doi
from rigor.domain.extraction.model import DetectedReference
from rigor.domain.extraction.text import clean

TYPES = {
    "article-journal": ReferenceType.ARTICLE,
    "article-magazine": ReferenceType.ARTICLE,
    "article-newspaper": ReferenceType.ARTICLE,
    "article": ReferenceType.ARTICLE,
    "paper-conference": ReferenceType.ARTICLE,
    "book": ReferenceType.BOOK,
    "chapter": ReferenceType.CHAPTER,
    "entry-encyclopedia": ReferenceType.CHAPTER,
    "thesis": ReferenceType.THESIS,
    "report": ReferenceType.REPORT,
    "webpage": ReferenceType.WEB,
    "post": ReferenceType.WEB,
    "post-weblog": ReferenceType.WEB,
    "dataset": ReferenceType.DATASET,
    "software": ReferenceType.SOFTWARE,
}


def read_csl(key: str, item: Mapping[str, object]) -> DetectedReference:
    return DetectedReference(
        key=key,
        data_source=ReferenceDataSource.REFERENCE_MANAGER,
        title=_text(item, "title"),
        authors=_authors(item.get("author")) or _authors(item.get("editor")),
        year=_year(item.get("issued")),
        venue=_text(item, "container-title") or _text(item, "publisher"),
        volume=_text(item, "volume"),
        pages=_text(item, "page"),
        doi=find_doi(_text(item, "DOI") or ""),
        isbn=_text(item, "ISBN"),
        url=_text(item, "URL"),
        abstract=_text(item, "abstract"),
        type=TYPES.get(str(item.get("type")), ReferenceType.OTHER),
    )


def _text(item: Mapping[str, object], field: str) -> str | None:
    value = item.get(field)
    return clean(str(value)) or None if isinstance(value, str | int) else None


def _authors(names: object) -> tuple[str, ...]:
    if not isinstance(names, list):
        return ()
    authors = (_author(name) for name in names if isinstance(name, dict))
    return tuple(author for author in authors if author)


def _author(name: Mapping[str, object]) -> str:
    particle = _text(name, "non-dropping-particle") or ""
    family = clean(f"{particle} {_text(name, 'family') or ''}")
    given = _text(name, "given")
    if family:
        return f"{family}, {given}" if given else family
    return _text(name, "literal") or ""


def _year(issued: object) -> int | None:
    """`{"date-parts": [["2021", 5]]}`; Zotero escribe a veces el año como texto."""
    if not isinstance(issued, dict):
        return None
    parts = issued.get("date-parts")
    first = parts[0] if isinstance(parts, list) and parts else None
    value = first[0] if isinstance(first, list) and first else None
    text = str(value if value is not None else issued.get("raw", ""))[:4]
    return int(text) if text.isascii() and text.isdigit() else None
