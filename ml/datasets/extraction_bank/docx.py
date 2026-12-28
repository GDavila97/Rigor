"""Escribe el DOCX a mano, con o sin los campos que deja el complemento de Zotero."""

import io
import json
import zipfile
from collections.abc import Sequence
from xml.sax.saxutils import escape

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

NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
RELATIONSHIPS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
HEADER = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml"
CONTENT_TYPES = (
    f'{HEADER}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels"'
    ' ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    f'<Override PartName="/word/document.xml" ContentType="{TYPE}.document.main+xml"/>'
    f'<Override PartName="/word/styles.xml" ContentType="{TYPE}.styles+xml"/>'
    f'<Override PartName="/word/footnotes.xml" ContentType="{TYPE}.footnotes+xml"/></Types>'
)
STYLES = (
    f'{HEADER}<w:styles xmlns:w="{NAMESPACE}"><w:style w:type="paragraph" w:styleId="Ttulo1">'
    '<w:name w:val="heading 1"/><w:pPr><w:outlineLvl w:val="0"/></w:pPr>'
    '<w:rPr><w:b/><w:sz w:val="28"/></w:rPr></w:style></w:styles>'
)
QUOTES = {"es": ("«", "»"), "en": ("“", "”")}


def write_docx(description: Description, *, with_zotero: bool) -> bytes:
    writer = _Writer(description, with_zotero=with_zotero)
    document = writer.write_document()
    package = "http://schemas.openxmlformats.org/package/2006/relationships"
    parts = {
        "[Content_Types].xml": CONTENT_TYPES,
        "_rels/.rels": f'{HEADER}<Relationships xmlns="{package}"><Relationship Id="rId1"'
        f' Type="{RELATIONSHIPS}/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": f'{HEADER}<Relationships xmlns="{package}">'
        f'<Relationship Id="rId1" Type="{RELATIONSHIPS}/styles" Target="styles.xml"/>'
        f'<Relationship Id="rId2" Type="{RELATIONSHIPS}/footnotes" Target="footnotes.xml"/>'
        "</Relationships>",
        "word/styles.xml": STYLES,
        "word/footnotes.xml": writer.write_footnotes(),
        "word/document.xml": document,
    }
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w", zipfile.ZIP_DEFLATED) as package_file:
        for name, part in parts.items():
            package_file.writestr(zipfile.ZipInfo(name), part)
    return content.getvalue()


def docx_marker(cite: Cite, description: Description, *, with_zotero: bool) -> str:
    """Zotero solo controla el paréntesis: el nombre del autor es texto de la frase."""
    before, marker = format_marker(cite, description)
    has_data = with_zotero and all(description.work(key).is_listed for key in cite.keys)
    return marker if has_data or description.style is Style.NUMERIC else before + marker


class _Writer:
    def __init__(self, description: Description, *, with_zotero: bool) -> None:
        self._description = description
        self._with_zotero = with_zotero
        self._notes: list[str] = []

    def write_document(self) -> str:
        language = self._description.language
        body = [
            _heading(self._description.title),
            f"<w:p>{_run(AUTHOR[language])}</w:p>",
            _heading(ABSTRACT[language]),
            f"<w:p>{_run(self._description.abstract)}</w:p>",
        ]
        for section in self._description.sections:
            body.append(_heading(section.heading))
            body += [f"<w:p>{self._runs(paragraph)}</w:p>" for paragraph in section.paragraphs]
        body.append(_heading(REFERENCES[language]))
        entries = [_run(format_entry(work, self._description)) for work in self._description.listed]
        if self._with_zotero:
            instruction = ' ADDIN ZOTERO_BIBL {"uncited":[],"custom":[]} CSL_BIBLIOGRAPHY '
            entries[0] = _field_start(instruction) + entries[0]
            entries[-1] += _field_character("end")
        body += [f"<w:p>{entry}</w:p>" for entry in entries]
        content = f"<w:body>{''.join(body)}</w:body>"
        return f'{HEADER}<w:document xmlns:w="{NAMESPACE}">{content}</w:document>'

    def write_footnotes(self) -> str:
        notes = "".join(
            f'<w:footnote w:id="{number}"><w:p>{note}</w:p></w:footnote>'
            for number, note in enumerate(self._notes, start=1)
        )
        return f'{HEADER}<w:footnotes xmlns:w="{NAMESPACE}">{notes}</w:footnotes>'

    def _runs(self, segments: Sequence[Segment]) -> str:
        opening, closing = QUOTES[self._description.language]
        runs = []
        for segment, following in zip(segments, [*segments[1:], None], strict=True):
            match segment:
                case Text(content):
                    is_raised = self._description.style is Style.SUPERSCRIPT
                    raised_next = is_raised and isinstance(following, Cite)
                    runs.append(_run(content.rstrip(" ") if raised_next else content))
                case Quote(content):
                    runs.append(_run(f"{opening}{content}{closing}"))
                case Note(content):
                    self._notes.append(self._runs(content))
                    runs.append(
                        f'<w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr>'
                        f'<w:footnoteReference w:id="{len(self._notes)}"/></w:r>'
                    )
                case Cite():
                    runs.append(self._cite(segment))
        return "".join(runs)

    def _cite(self, cite: Cite) -> str:
        before, marker = format_marker(cite, self._description)
        run = _run(marker, raised=self._description.style is Style.SUPERSCRIPT)
        works = [self._description.work(key) for key in cite.keys]
        if self._with_zotero and all(work.is_listed for work in works):
            items = [
                {
                    "id": position,
                    "uris": [f"http://zotero.org/groups/local/bank/items/{work.key}"],
                    "itemData": {**work.data, "id": position},
                    **({"locator": cite.page, "label": "page"} if cite.page else {}),
                    **({"suppress-author": True} if cite.is_narrative else {}),
                }
                for position, work in enumerate(works, start=1)
            ]
            data = json.dumps(
                {
                    "citationID": "".join(cite.keys)[:8],
                    "properties": {"formattedCitation": marker, "plainCitation": marker},
                    "citationItems": items,
                    "schema": "https://github.com/citation-style-language/schema/raw/master/"
                    "csl-citation.json",
                },
                ensure_ascii=False,
            )
            instruction = f" ADDIN ZOTERO_ITEM CSL_CITATION {data} "
            run = _field_start(instruction) + run + _field_character("end")
        return (_run(before) if before else "") + run


def _heading(text: str) -> str:
    return f'<w:p><w:pPr><w:pStyle w:val="Ttulo1"/></w:pPr>{_run(text)}</w:p>'


def _run(text: str, *, raised: bool = False) -> str:
    properties = '<w:rPr><w:vertAlign w:val="superscript"/></w:rPr>' if raised else ""
    return f'<w:r>{properties}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def _field_start(instruction: str) -> str:
    return (
        _field_character("begin")
        + f'<w:r><w:instrText xml:space="preserve">{escape(instruction)}</w:instrText></w:r>'
        + _field_character("separate")
    )


def _field_character(kind: str) -> str:
    return f'<w:r><w:fldChar w:fldCharType="{kind}"/></w:r>'
