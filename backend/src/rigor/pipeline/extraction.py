"""Lee el documento, detecta citas y referencias, y las guarda sin perder las correcciones."""

import json
from collections.abc import Sequence
from io import BytesIO
from pathlib import PurePath
from uuid import UUID

from rigor.domain.extraction.assembly import assemble
from rigor.domain.extraction.merging import (
    MAX_CITATIONS,
    MAX_PARAGRAPH_LENGTH,
    MAX_REFERENCES,
    ExtractionChanges,
    StoredExtraction,
    merge,
)
from rigor.domain.extraction.model import Extraction, Paragraph
from rigor.domain.projects import DocumentVersion, ReferenceFile
from rigor.domain.validation import JsonObject
from rigor.pipeline.runner import JobStoppedError, Step, StepContext, StepError
from rigor.ports.extractor import ExtractionError, ExtractionFailure, Extractors, SourceDocument
from rigor.ports.file_storage import FileExtension, FileStorage
from rigor.ports.unit_of_work import UnitOfWork, UnitOfWorkFactory


def build_extraction_steps(
    open_unit_of_work: UnitOfWorkFactory, storage: FileStorage, extractors: Extractors
) -> Sequence[Step]:
    def extract(context: StepContext) -> JsonObject:
        version_id = context.job.document_version_id
        with open_unit_of_work() as work:
            version = _require(work.document_versions.get(version_id))
            files = work.document_versions.list_reference_files(version_id)
        try:
            extraction = _read(version, files, storage, extractors)
        except ExtractionError as error:
            raise StepError(error.failure.value, is_permanent=error.is_permanent) from None
        _save(version, extraction, open_unit_of_work, storage)
        # Solo cantidades: el punto de control no guarda texto del documento.
        return {
            "paragraphs": len(extraction.paragraphs),
            "citations": len(extraction.citations),
            "references": len(extraction.references),
        }

    return (Step("extract", extract),)


def _read(
    version: DocumentVersion,
    files: Sequence[ReferenceFile],
    storage: FileStorage,
    extractors: Extractors,
) -> Extraction:
    bibliographies = []
    for item in files:
        with storage.open(item.file_path) as file:
            bibliographies.append(file.read())
    extension = FileExtension(PurePath(version.file_path.value).suffix.removeprefix("."))
    with storage.open(version.file_path) as content:
        raw = extractors[version.format].read(SourceDocument(content, extension, bibliographies))
    if (
        any(len(paragraph.text) > MAX_PARAGRAPH_LENGTH for paragraph in raw.paragraphs)
        or sum(len(paragraph.hints) for paragraph in raw.paragraphs) > MAX_CITATIONS
    ):
        raise ExtractionError(ExtractionFailure.TOO_COMPLEX)
    extraction = assemble(raw)
    if len(extraction.citations) > MAX_CITATIONS or len(extraction.references) > MAX_REFERENCES:
        raise ExtractionError(ExtractionFailure.TOO_COMPLEX)
    return extraction


def _save(
    version: DocumentVersion,
    extraction: Extraction,
    open_unit_of_work: UnitOfWorkFactory,
    storage: FileStorage,
) -> None:
    text = storage.save_project_file(
        version.project_id, BytesIO(_dump(extraction.paragraphs)), FileExtension.JSON
    )
    try:
        with open_unit_of_work() as work:
            current = _require(work.document_versions.lock(version.id))
            stored = StoredExtraction(
                references=work.references.list_by_document_version(version.id),
                citations=work.citations.list_by_document_version(version.id),
                links=work.citations.list_references_by_document_version(version.id),
            )
            _apply(work, merge(version.id, stored, extraction))
            work.document_versions.update(current.with_extraction(text.path, extraction.warnings))
            work.commit()
    except Exception:
        storage.delete_file(text.path)
        raise
    if current.extracted_text_path:
        storage.delete_file(current.extracted_text_path)


def _apply(work: UnitOfWork, changes: ExtractionChanges) -> None:
    replaced: list[UUID] = [*changes.removed_citations, *changes.relinked_citations]
    work.citations.remove_all_references(replaced)
    work.citations.delete_many(changes.removed_citations)
    work.references.delete_many(changes.removed_references)
    work.references.update_many(changes.updated_references)
    work.references.add_many(changes.added_references)
    work.citations.update_many(changes.updated_citations)
    work.citations.add_many(changes.added_citations)
    work.citations.add_references(changes.links)


def _require(version: DocumentVersion | None) -> DocumentVersion:
    if version is None:
        raise JobStoppedError
    return version


def _dump(paragraphs: Sequence[Paragraph]) -> bytes:
    content = [
        {"text": item.text, "kind": item.kind, "page": item.page, "start": item.start}
        for item in paragraphs
    ]
    return json.dumps({"paragraphs": content}, ensure_ascii=False).encode()
