"""Lee bibliografías de LaTeX: archivos .bib, .bbl y el entorno `thebibliography`."""

import re
from collections.abc import Mapping
from dataclasses import replace
from itertools import pairwise

from rigor.adapters.documents.latex_source import Scanner
from rigor.adapters.documents.latex_text import to_plain_text
from rigor.domain.bibliography import ReferenceDataSource, ReferenceType
from rigor.domain.extraction.entries import find_doi, read_entry
from rigor.domain.extraction.model import DetectedReference

ENTRY = re.compile(r"@\s*([A-Za-z]+)\s*(?=\{)")
FIELD = re.compile(r"\s*,?\s*([A-Za-z][\w:.-]*)\s*=\s*")
BARE_VALUE = re.compile(r"[^\s,#{}\"]+")
JOIN = re.compile(r"\s*#\s*")
NAME_SEPARATOR = re.compile(r"\s+and\s+", re.IGNORECASE)
BIBITEM = re.compile(r"\\bibitem\b")
BIBLATEX_ENTRY = re.compile(r"\\entry\{([^{}]+)\}\{([^{}]+)\}")
BIBLATEX_FIELD = re.compile(r"\\field\{(\w+)\}")
BIBLATEX_NAMES = re.compile(r"\\name\{(?:author|editor)\}\{\d+\}\{[^{}]*\}")
BIBLATEX_NAME_PART = re.compile(r"\b(family|given)=(?=\{)")
BIBLATEX_DOI = re.compile(r"\\verb\{doi\}\s*\\verb\s+(\S+)")
VENUES = ("journal", "journaltitle", "booktitle", "publisher", "school", "institution")
TYPES = {
    "article": ReferenceType.ARTICLE,
    "inproceedings": ReferenceType.ARTICLE,
    "conference": ReferenceType.ARTICLE,
    "book": ReferenceType.BOOK,
    "inbook": ReferenceType.CHAPTER,
    "incollection": ReferenceType.CHAPTER,
    "phdthesis": ReferenceType.THESIS,
    "mastersthesis": ReferenceType.THESIS,
    "thesis": ReferenceType.THESIS,
    "techreport": ReferenceType.REPORT,
    "report": ReferenceType.REPORT,
    "online": ReferenceType.WEB,
    "electronic": ReferenceType.WEB,
    "dataset": ReferenceType.DATASET,
    "software": ReferenceType.SOFTWARE,
}
NOT_REFERENCES = {"comment", "preamble", "string"}


def read_bib(source: str) -> list[DetectedReference]:
    scanner = Scanner(source)
    strings: dict[str, str] = {}
    references = []
    position = 0
    while entry := ENTRY.search(source, position):
        position = entry.end()
        group = scanner.group(position)
        if group is None:
            continue
        position = group[1]
        kind = entry[1].lower()
        if kind == "string":
            strings |= _read_fields(scanner, *group, strings)
        elif kind not in NOT_REFERENCES:
            key, _comma, _rest = source[slice(*group)].partition(",")
            fields = _read_fields(scanner, group[0] + len(key), group[1], strings)
            references.append(_to_reference(key.strip(), kind, fields))
    return references


def read_bbl(source: str) -> list[DetectedReference]:
    entries = list(BIBLATEX_ENTRY.finditer(source))
    if not entries:
        return read_bibitems(source)
    limits = [*(entry.start() for entry in entries[1:]), len(source)]
    return [
        _read_biblatex_entry(entry[1], entry[2], source[entry.end() : limit])
        for entry, limit in zip(entries, limits, strict=True)
    ]


def read_bibitems(source: str) -> list[DetectedReference]:
    scanner = Scanner(source)
    starts = [match.end() for match in BIBITEM.finditer(source)]
    references = []
    for number, (start, end) in enumerate(pairwise([*starts, len(source)]), start=1):
        label = scanner.optional(start)
        key = scanner.group(label[1] + 1 if label else start)
        if key is None:
            continue
        content = source[key[1] + 1 : end].removesuffix("\\bibitem")
        text = to_plain_text(content.partition("\\end{thebibliography}")[0])
        if text:
            references.append(replace(read_entry(text, text, number), key=source[slice(*key)]))
    return references


def _read_fields(
    scanner: Scanner, start: int, end: int, strings: Mapping[str, str]
) -> dict[str, str]:
    fields: dict[str, str] = {}
    position = start
    while field := FIELD.match(scanner.source, position, end):
        value, position = _read_value(scanner, field.end(), end, strings)
        fields.setdefault(field[1].lower(), value)
        if position == field.end():
            break
    return fields


def _read_value(
    scanner: Scanner, position: int, end: int, strings: Mapping[str, str]
) -> tuple[str, int]:
    parts = []
    while position < end:
        if group := scanner.group(position):
            parts.append(scanner.source[slice(*group)])
            position = group[1] + 1
        elif scanner.source[position] == '"':
            close = _closing_quote(scanner, position + 1, end)
            parts.append(scanner.source[position + 1 : close])
            position = close + 1
        elif bare := BARE_VALUE.match(scanner.source, position, end):
            parts.append(strings.get(bare[0].lower(), bare[0]))
            position = bare.end()
        join = JOIN.match(scanner.source, position, end)
        if join is None:
            break
        position = join.end()
    return "".join(parts), position


def _closing_quote(scanner: Scanner, position: int, end: int) -> int:
    while position < end and scanner.source[position] != '"':
        group = scanner.group(position) if scanner.source[position] == "{" else None
        position = group[1] + 1 if group else position + 1
    return position


def _to_reference(key: str, kind: str, fields: Mapping[str, str]) -> DetectedReference:
    def text(*names: str) -> str | None:
        return next((plain for name in names if (plain := _plain(fields.get(name, "")))), None)

    year = re.search(r"\b\d{4}\b", fields.get("year") or fields.get("date") or "")
    pages = text("pages")
    return DetectedReference(
        key=key,
        data_source=ReferenceDataSource.REFERENCE_MANAGER,
        title=text("title"),
        authors=_read_names(fields.get("author") or fields.get("editor") or ""),
        year=int(year[0]) if year else None,
        venue=text(*VENUES),
        volume=text("volume"),
        pages=re.sub(r"\s*[–—-]+\s*", "-", pages) if pages else None,
        doi=find_doi(fields.get("doi", "").replace("\\", "")),
        isbn=text("isbn"),
        # Una dirección no es prosa: `~` y `--` son parte de ella.
        url=fields.get("url", "").replace("\\", "").strip() or None,
        abstract=text("abstract"),
        type=TYPES.get(kind, ReferenceType.OTHER),
    )


def _plain(value: str) -> str:
    return to_plain_text(value) if value else ""


def _read_names(value: str) -> tuple[str, ...]:
    names = (_read_name(name) for name in _split_names(value))
    return tuple(name for name in names if name and name != "others")


def _split_names(value: str) -> list[str]:
    """Separa por «and», salvo dentro de llaves: `{Ciencia and Sociedad}` es un solo nombre."""
    scanner = Scanner(value)
    names = []
    start = position = 0
    while position < len(value):
        group = scanner.group(position) if value[position] == "{" else None
        if group:
            position = group[1] + 1
        elif separator := NAME_SEPARATOR.match(value, position):
            names.append(value[start:position])
            start = position = separator.end()
        else:
            position += 1
    return [*names, value[start:]]


def _read_name(value: str) -> str:
    value = value.strip()
    is_whole = value.startswith("{") and Scanner(value).group(0) == (1, len(value) - 1)
    name = _plain(value)
    if is_whole or not name:
        return name
    if "," in name:
        parts = [part.strip() for part in name.split(",")]
        return f"{parts[0]}, {parts[-1]}"
    words = name.split()
    first = len(words) - 1
    while first > 1 and words[first - 1].islower():
        first -= 1
    return f"{' '.join(words[first:])}, {' '.join(words[:first])}" if first else name


def _read_biblatex_entry(key: str, kind: str, body: str) -> DetectedReference:
    scanner = Scanner(body)
    fields: dict[str, str] = {}
    for match in BIBLATEX_FIELD.finditer(body):
        if group := scanner.group(match.end()):
            fields[match[1]] = body[slice(*group)]
    names = BIBLATEX_NAMES.search(body)
    if names and (group := scanner.group(names.end())):
        parts = [
            (part[1], body[slice(*value)])
            for part in BIBLATEX_NAME_PART.finditer(body, *group)
            if (value := scanner.group(part.end()))
        ]
        fields["author"] = _join_names(parts)
    if doi := BIBLATEX_DOI.search(body):
        fields["doi"] = doi[1]
    return _to_reference(key, kind, fields)


def _join_names(parts: list[tuple[str, str]]) -> str:
    names: list[str] = []
    for part, value in parts:
        if part == "family":
            names.append(value)
        elif names:
            names[-1] += f", {value}"
    return " and ".join(names)
