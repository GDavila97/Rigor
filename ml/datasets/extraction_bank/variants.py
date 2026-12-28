"""Las variantes de cada documento: el mismo contenido en DOCX, LaTeX y PDF."""

import json
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from enum import StrEnum
from functools import partial
from io import BytesIO
from pathlib import Path

from extraction_bank.answers import Answers, build_answers
from extraction_bank.description import Description, load_all
from extraction_bank.docx import docx_marker, write_docx
from extraction_bank.evaluation import Result, evaluate
from extraction_bank.latex import latex_marker, write_latex
from extraction_bank.pdf import pdf_marker, write_pdf
from rigor.adapters.documents.docx import DocxExtractor
from rigor.adapters.documents.grobid import FulltextService, PdfExtractor
from rigor.adapters.documents.latex import LatexExtractor
from rigor.domain.extraction.assembly import assemble
from rigor.domain.extraction.model import Extraction
from rigor.ports.extractor import Extractor, SourceDocument
from rigor.ports.file_storage import FileExtension


class Variant(StrEnum):
    DOCX = "docx"
    DOCX_ZOTERO = "docx-zotero"
    LATEX = "latex"
    PDF = "pdf"


EXTENSIONS = {
    Variant.DOCX: FileExtension.DOCX,
    Variant.DOCX_ZOTERO: FileExtension.DOCX,
    Variant.LATEX: FileExtension.ZIP,
    Variant.PDF: FileExtension.PDF,
}


@dataclass(frozen=True, slots=True)
class BankDocument:
    name: str
    kind: Variant
    content: bytes
    answers: Answers


def build_variants() -> Iterator[BankDocument]:
    for description in load_all():
        yield from _build(description)


def write_bank(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    for item in build_variants():
        variant = "-zotero" if item.kind is Variant.DOCX_ZOTERO else ""
        name = f"{item.name}{variant}.{EXTENSIONS[item.kind]}"
        (output / name).write_bytes(item.content)
        answers = json.dumps(asdict(item.answers), ensure_ascii=False, indent=2)
        (output / f"{name}.answers.json").write_text(f"{answers}\n")


def extract(item: BankDocument, service: FulltextService | None = None) -> Extraction:
    source = SourceDocument(BytesIO(item.content), EXTENSIONS[item.kind])
    return assemble(_extractor(item.kind, service).read(source))


def measure(item: BankDocument, service: FulltextService | None = None) -> Result:
    return evaluate(extract(item, service), item.answers)


def _build(description: Description) -> Iterator[BankDocument]:
    for kind, with_zotero in ((Variant.DOCX, False), (Variant.DOCX_ZOTERO, True)):
        marker = partial(docx_marker, description=description, with_zotero=with_zotero)
        content = write_docx(description, with_zotero=with_zotero)
        yield BankDocument(description.name, kind, content, build_answers(description, marker))
    yield BankDocument(
        description.name,
        Variant.LATEX,
        write_latex(description),
        build_answers(description, partial(latex_marker, description=description)),
    )
    yield BankDocument(
        description.name,
        Variant.PDF,
        write_pdf(description),
        build_answers(description, partial(pdf_marker, description=description)),
    )


def _extractor(kind: Variant, service: FulltextService | None) -> Extractor:
    if kind is Variant.LATEX:
        return LatexExtractor()
    if kind is Variant.PDF:
        if service is None:
            raise ValueError("Los PDF necesitan GROBID o respuestas grabadas")
        return PdfExtractor(service)
    return DocxExtractor()
