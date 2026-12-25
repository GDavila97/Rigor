from dataclasses import dataclass
from typing import BinaryIO
from uuid import UUID

from rigor.domain.errors import NotFoundError
from rigor.domain.sources import EvidenceLevel, SharedFile, SourceOrigin, SourceText
from rigor.ports.file_storage import FileExtension, FileStorage
from rigor.ports.unit_of_work import UnitOfWorkFactory


@dataclass(frozen=True, slots=True)
class AttachOpenAccessSource:
    """Guarda una fuente abierta una sola vez, aunque la usen varias referencias."""

    open_unit_of_work: UnitOfWorkFactory
    storage: FileStorage

    def __call__(self, *, reference_id: UUID, origin_url: str, content: BinaryIO) -> SourceText:
        stored = self.storage.save_shared_file(content, FileExtension.PDF)
        candidate = SharedFile(sha256=stored.sha256, file_path=stored.path)
        try:
            with self.open_unit_of_work() as work:
                shared = work.shared_files.acquire(candidate)
                source_text = SourceText(
                    reference_id=reference_id,
                    shared_file_id=shared.id,
                    level=EvidenceLevel.FULL_TEXT,
                    source=SourceOrigin.OPEN_ACCESS,
                    origin_url=origin_url,
                    file_path=shared.file_path,
                    sha256=shared.sha256,
                )
                work.source_texts.add(source_text)
                work.commit()
        except Exception:
            self.storage.delete_file(stored.path)
            raise
        if shared.id != candidate.id:
            self.storage.delete_file(stored.path)
        return source_text


@dataclass(frozen=True, slots=True)
class RemoveSourceText:
    open_unit_of_work: UnitOfWorkFactory
    storage: FileStorage

    def __call__(self, source_text_id: UUID) -> None:
        with self.open_unit_of_work() as work:
            source_text = work.source_texts.delete(source_text_id)
            if source_text is None:
                raise NotFoundError("No existe el texto fuente")
            unused_paths = [source_text.extracted_text_path]
            if source_text.shared_file_id is None:
                unused_paths.append(source_text.file_path)
            elif released := work.shared_files.release(source_text.shared_file_id):
                unused_paths.append(released.file_path)
            work.commit()
        for path in filter(None, unused_paths):
            self.storage.delete_file(path)
