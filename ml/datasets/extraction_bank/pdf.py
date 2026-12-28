"""Compone el PDF con Typst, que solo se usa aquí: la app nunca genera ni compila documentos."""

import json
from collections.abc import Sequence

import typst

from extraction_bank.description import (
    ABSTRACT,
    AUTHOR,
    REFERENCES,
    Cite,
    Description,
    Note,
    Quote,
    Segment,
    Style,
    Text,
)
from extraction_bank.formatting import format_entry, format_marker

QUOTES = {"es": ("«", "»"), "en": ("“", "”")}
LAYOUT = """#set page(paper: "a4", margin: 2.5cm, numbering: "1")
#set text(size: 11pt, lang: "%s", hyphenate: false)
#set par(justify: true, spacing: 1.1em)
#show heading: set block(above: 1.6em, below: 1em)
"""


def write_pdf(description: Description) -> bytes:
    title = _string(description.title)
    parts = [
        LAYOUT % description.language,
        f'#align(center, text(size: 17pt, weight: "bold", {title}))',
        f"#align(center, {_string(AUTHOR[description.language])})",
        f"#heading({_string(ABSTRACT[description.language])})",
        f"#{_string(description.abstract)}",
    ]
    for section in description.sections:
        parts.append(f"#heading({_string(section.heading)})")
        parts += [_write(paragraph, description) for paragraph in section.paragraphs]
    parts.append(f"#heading({_string(REFERENCES[description.language])})")
    parts += [
        f"#par(hanging-indent: 1.5em, {_string(format_entry(work, description))})"
        for work in description.listed
    ]
    content = typst.compile("\n\n".join(parts).encode())
    if not isinstance(content, bytes):
        raise TypeError("Typst no devolvió un solo PDF")
    return content


def pdf_marker(cite: Cite, description: Description) -> str:
    before, marker = format_marker(cite, description)
    return marker if description.style is Style.NUMERIC else before + marker


def _write(segments: Sequence[Segment], description: Description) -> str:
    opening, closing = QUOTES[description.language]
    parts = []
    for segment, following in zip(segments, [*segments[1:], None], strict=True):
        match segment:
            case Text(content):
                raised_next = description.style is Style.SUPERSCRIPT and isinstance(following, Cite)
                parts.append(f"#{_string(content.rstrip(' ') if raised_next else content)}")
            case Quote(content):
                parts.append(f"#{_string(f'{opening}{content}{closing}')}")
            case Note(content):
                parts.append(f"#footnote[{_write(content, description)}]")
            case Cite():
                before, marker = format_marker(segment, description)
                if description.style is Style.SUPERSCRIPT:
                    parts.append(f"#super({_string(marker)})")
                else:
                    parts.append(f"#{_string(before + marker)}")
    return "".join(f"{part};" for part in parts)


def _string(text: str) -> str:
    """Las cadenas de Typst se escapan como las de JSON, sin las secuencias `\\uXXXX`."""
    return json.dumps(text, ensure_ascii=False)
