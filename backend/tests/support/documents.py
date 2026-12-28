"""Documentos mínimos para las pruebas de extracción."""

import json
import zipfile
from collections.abc import Mapping, Sequence
from io import BytesIO
from pathlib import Path
from typing import BinaryIO
from xml.sax.saxutils import escape

from rigor.domain.extraction.assembly import assemble
from rigor.domain.extraction.model import (
    DetectedCitation,
    Extraction,
    ParagraphKind,
    RawDocument,
    RawParagraph,
)
from rigor.domain.projects import DocumentFormat
from rigor.ports.extractor import Extractor, SourceDocument
from rigor.ports.file_storage import FileExtension

RECORDED_TEI = Path(__file__).parents[1] / "fixtures" / "tei"
WORD_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
EMPTY_PDF = b"%PDF-1.7\n"
CONTENT_TYPES = (
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>'
)
MORENO: Mapping[str, object] = {
    "id": 1,
    "type": "article-journal",
    "title": "Un estudio de prueba",
    "author": [{"family": "Moreno", "given": "Ana"}],
    "issued": {"date-parts": [["2021", 5]]},
    "container-title": "Revista de Pruebas",
    "volume": "4",
    "page": "10-20",
    "DOI": "10.0000/PRUEBA",
}


class RecordedGrobid:
    """Responde con un TEI que GROBID produjo antes, para no necesitar el servicio."""

    def __init__(self, content: bytes) -> None:
        self.content = content

    @classmethod
    def load(cls, name: str) -> "RecordedGrobid":
        return cls((RECORDED_TEI / f"{name}.tei.xml").read_bytes())

    def process(self, pdf: BinaryIO) -> bytes:
        assert pdf.read(5) == b"%PDF-"
        return self.content


def extract(extractor: Extractor, content: bytes, extension: FileExtension) -> Extraction:
    return assemble(extractor.read(SourceDocument(BytesIO(content), extension)))


def make_zip(files: Mapping[str, str | bytes]) -> bytes:
    content = BytesIO()
    with zipfile.ZipFile(content, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, value in files.items():
            archive.writestr(name, value)
    return content.getvalue()


def make_docx(body: str, parts: Mapping[str, str | bytes] | None = None) -> bytes:
    return make_zip(
        {
            "[Content_Types].xml": CONTENT_TYPES,
            "word/document.xml": _part("document", f"<w:body>{body}</w:body>"),
            **(parts or {}),
        }
    )


def make_styles(content: str) -> str:
    return _part("styles", content)


def make_footnotes(notes: Mapping[int, str]) -> str:
    return _part(
        "footnotes",
        "".join(
            f'<w:footnote w:id="{number}">{content}</w:footnote>'
            for number, content in notes.items()
        ),
    )


def _part(name: str, content: str) -> str:
    return f'<w:{name} xmlns:w="{WORD_NAMESPACE}">{content}</w:{name}>'


def paragraph(*runs: str, properties: str = "") -> str:
    """Cada trozo es texto simple o XML ya escrito."""
    content = "".join(run if run.startswith("<") else text_run(run) for run in runs)
    return f"<w:p><w:pPr>{properties}</w:pPr>{content}</w:p>"


def text_run(text: str, properties: str = "") -> str:
    return f'<w:r><w:rPr>{properties}</w:rPr><w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def superscript(text: str) -> str:
    return text_run(text, '<w:vertAlign w:val="superscript"/>')


def field_run(instruction: str, result: str) -> str:
    def character(kind: str) -> str:
        return f'<w:r><w:fldChar w:fldCharType="{kind}"/></w:r>'

    return (
        f"{character('begin')}<w:r><w:instrText>{escape(instruction)}</w:instrText></w:r>"
        f"{character('separate')}{text_run(result)}{character('end')}"
    )


def citation_data(*works: Mapping[str, object], **item: object) -> str:
    items = [
        {"id": work["id"], "uris": [f"http://zotero.org/{work['id']}"], "itemData": work, **item}
        for work in works
    ]
    return json.dumps({"citationItems": items})


def zotero(result: str, *works: Mapping[str, object], **item: object) -> str:
    return field_run(f" ADDIN ZOTERO_ITEM CSL_CITATION {citation_data(*works, **item)} ", result)


def detect(
    *body: str | RawParagraph,
    references: Sequence[str] = (),
    document_format: DocumentFormat = DocumentFormat.DOCX,
) -> Extraction:
    """Extrae de un documento sin citas incrustadas."""
    paragraphs = [
        item if isinstance(item, RawParagraph) else RawParagraph(text=item) for item in body
    ]
    if references:
        paragraphs.append(RawParagraph(text="Referencias", kind=ParagraphKind.HEADING))
        paragraphs.extend(RawParagraph(text=entry) for entry in references)
    return assemble(RawDocument(format=document_format, paragraphs=tuple(paragraphs)))


def linked(citation: DetectedCitation) -> list[str]:
    return [link.key for link in citation.links]


def full_text(extraction: Extraction) -> str:
    return "\n".join(item.text for item in extraction.paragraphs)
