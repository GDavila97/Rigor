"""Descripción de un documento: párrafos con citas marcadas y su bibliografía."""

import json
import re
import tomllib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

ROOT = Path(__file__).parent
AUTHOR = {"es": "Autoría de Ejemplo", "en": "Sample Author"}
ABSTRACT = {"es": "Resumen", "en": "Abstract"}
REFERENCES = {"es": "Referencias", "en": "References"}
SEGMENT = re.compile(
    r"<note>(?P<note>.*?)</note>"
    r"|<q work=\"(?P<quoted_key>[\w-]+)\">(?P<quote>.*?)</q>"
    r"|\[(?P<group>@[^\]]+)\]"
    r"|@(?P<narrative>[\w-]+)(?: \[(?P<page>\d+)\])?",
    re.DOTALL,
)


class Style(StrEnum):
    AUTHOR_YEAR = "author_year"
    NUMERIC = "numeric"
    SUPERSCRIPT = "superscript"


@dataclass(frozen=True, slots=True)
class Work:
    """Obra en CSL-JSON. `is_listed` es falso si se cita sin estar en la bibliografía."""

    key: str
    data: dict[str, object]
    is_listed: bool = True
    suffix: str = ""

    @property
    def authors(self) -> list[tuple[str, str]]:
        names = self.data["author"]
        if not isinstance(names, list):
            raise TypeError("author debe ser una lista")
        return [
            (str(name.get("family") or name["literal"]), str(name.get("given", "")))
            for name in names
        ]

    @property
    def year(self) -> int:
        issued = self.data["issued"]
        if not isinstance(issued, dict):
            raise TypeError("issued debe ser un objeto")
        return int(issued["date-parts"][0][0])

    def text(self, field: str) -> str:
        return str(self.data.get(field, ""))


@dataclass(frozen=True, slots=True)
class Text:
    content: str


@dataclass(frozen=True, slots=True)
class Quote:
    content: str
    key: str


@dataclass(frozen=True, slots=True)
class Cite:
    keys: tuple[str, ...]
    page: str | None = None
    is_narrative: bool = False


@dataclass(frozen=True, slots=True)
class Note:
    segments: tuple["Text | Quote | Cite | Note", ...]


type Segment = Text | Quote | Cite | Note


@dataclass(frozen=True, slots=True)
class Section:
    heading: str
    paragraphs: tuple[tuple[Segment, ...], ...]


@dataclass(frozen=True, slots=True)
class Description:
    name: str
    language: str
    style: Style
    title: str
    abstract: str
    sections: tuple[Section, ...]
    works: tuple[Work, ...]

    @property
    def listed(self) -> tuple[Work, ...]:
        return tuple(work for work in self.works if work.is_listed)

    def work(self, key: str) -> Work:
        return next(work for work in self.works if work.key == key)

    def number(self, key: str) -> int:
        return [work.key for work in self.listed].index(key) + 1


def load_all() -> list[Description]:
    return [load(path) for path in sorted((ROOT / "documents").glob("*.toml"))]


def load(path: Path) -> Description:
    data = tomllib.loads(path.read_text())
    library = {item["id"]: item for item in json.loads((ROOT / "references.json").read_text())}
    sections = tuple(
        Section(
            section["heading"],
            tuple(tuple(_parse(" ".join(text.split()))) for text in section["paragraphs"]),
        )
        for section in data["sections"]
    )
    style = Style(data["style"])
    works = [
        Work(key, library[key], suffix=data.get("suffixes", {}).get(key, ""))
        for key in data["references"]
    ]
    if style is Style.AUTHOR_YEAR:
        works.sort(key=lambda work: (work.authors[0][0].casefold(), work.year, work.suffix))
    for item in data.get("unlisted", []):
        works.append(Work(item["id"], item, is_listed=False))
    return Description(
        name=path.stem,
        language=data["language"],
        style=style,
        title=data["title"],
        abstract=" ".join(data["abstract"].split()),
        sections=sections,
        works=tuple(works),
    )


def _parse(text: str) -> Iterator[Segment]:
    position = 0
    for match in SEGMENT.finditer(text):
        if match.start() > position:
            yield Text(text[position : match.start()])
        position = match.end()
        if match["note"]:
            yield Note(tuple(_parse(match["note"])))
        elif match["quote"]:
            yield Quote(match["quote"], match["quoted_key"])
        elif match["group"]:
            yield _parse_group(match["group"])
        else:
            yield Cite((match["narrative"],), match["page"], is_narrative=True)
    if position < len(text):
        yield Text(text[position:])


def _parse_group(content: str) -> Cite:
    keys, _separator, page = content.partition(", p. ")
    return Cite(tuple(key.strip().removeprefix("@") for key in keys.split(";")), page or None)


def cites(segments: Sequence[Segment]) -> Iterator[Cite]:
    for segment in segments:
        if isinstance(segment, Cite):
            yield segment
        elif isinstance(segment, Note):
            yield from cites(segment.segments)
