"""Escribe el proyecto LaTeX: un .zip con el documento, una sección aparte y el .bib."""

import io
import re
import zipfile
from collections.abc import Sequence

from extraction_bank.description import (
    AUTHOR,
    Cite,
    Description,
    Note,
    Quote,
    Segment,
    Style,
    Text,
    Work,
    cites,
)

SPECIAL = re.compile(r"[&%$#_{}]")
QUOTES = {"es": ("<<", ">>"), "en": ("``", "''")}
PREAMBLE = r"""\documentclass{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage[%(options)s]{natbib}
\title{%(title)s}
\author{%(author)s}
\begin{document}
\maketitle
\begin{abstract}
%(abstract)s
\end{abstract}
"""


def write_latex(description: Description) -> bytes:
    sections = [
        f"\\section{{{_escape(section.heading)}}}\n\n"
        + "\n\n".join(_write(paragraph, description) for paragraph in section.paragraphs)
        for section in description.sections
    ]
    options = "round" if description.style is Style.AUTHOR_YEAR else "numbers,sort&compress"
    main = PREAMBLE % {
        "options": options,
        "title": _escape(description.title),
        "author": AUTHOR[description.language],
        "abstract": _escape(description.abstract),
    }
    main += "\\input{sections/first}\n\n" + "\n\n".join(sections[1:])
    cited = {
        key
        for section in description.sections
        for paragraph in section.paragraphs
        for cite in cites(paragraph)
        for key in cite.keys
    }
    uncited = [work.key for work in description.listed if work.key not in cited]
    main += "".join(f"\n\\nocite{{{key}}}" for key in uncited)
    main += "\n% \\cite{comentada}\n\\bibliographystyle{plainnat}\n\\bibliography{references}\n"
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w", zipfile.ZIP_DEFLATED) as project:
        for name, text in {
            "main.tex": f"{main}\\end{{document}}\n",
            "sections/first.tex": f"{sections[0]}\n",
            "references.bib": "\n".join(map(_write_entry, description.listed)),
        }.items():
            project.writestr(zipfile.ZipInfo(name), text)
    return content.getvalue()


def latex_marker(cite: Cite, description: Description) -> str:
    page = f"[p.~{cite.page}]" if cite.page else ""
    command = "cite"
    if description.style is Style.AUTHOR_YEAR:
        command = "citet" if cite.is_narrative else "citep"
    return f"\\{command}{page}{{{','.join(cite.keys)}}}"


def _write(segments: Sequence[Segment], description: Description) -> str:
    opening, closing = QUOTES[description.language]
    parts = []
    for segment in segments:
        match segment:
            case Text(content):
                parts.append(_escape(content))
            case Quote(content):
                parts.append(f"{opening}{_escape(content)}{closing}")
            case Note(content):
                parts.append(f"\\footnote{{{_write(content, description)}}}")
            case Cite():
                parts.append(latex_marker(segment, description))
    return "".join(parts)


def _write_entry(work: Work) -> str:
    authors = " and ".join(
        f"{family}, {given}" if given else f"{{{family}}}" for family, given in work.authors
    )
    fields = {
        "author": authors,
        "title": f"{{{_escape(work.text('title'))}}}",
        "journal": _escape(work.text("container-title")),
        "year": str(work.year),
        "volume": work.text("volume"),
        "number": work.text("issue"),
        "pages": work.text("page"),
        "doi": work.text("DOI"),
    }
    lines = "".join(f"  {name} = {{{value}}},\n" for name, value in fields.items() if value)
    return f"@article{{{work.key},\n{lines}}}\n"


def _escape(text: str) -> str:
    return SPECIAL.sub(lambda match: f"\\{match[0]}", text)
