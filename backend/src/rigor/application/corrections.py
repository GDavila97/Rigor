"""Lo que la persona corrige de una extracción. Queda marcado para que otra no lo sobrescriba."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from rigor.application.extraction import lock_document
from rigor.domain.bibliography import Reference, ReferenceDataSource, ReferenceType
from rigor.domain.citations import Citation, CitationReference
from rigor.domain.errors import ConflictError, NotFoundError
from rigor.domain.extraction.linking import reference_name
from rigor.domain.extraction.merging import MAX_REFERENCES, unique_key
from rigor.domain.validation import require, require_positive, require_text, utc_now
from rigor.domain.values import RecordOrigin
from rigor.ports.unit_of_work import UnitOfWork, UnitOfWorkFactory

CITATION_NOT_FOUND = "No existe la cita"
REFERENCE_NOT_FOUND = "No existe la referencia"
MAX_AUTHORS = 200
MAX_YEAR = 9_999
FIELD_LIMITS = {
    "title": 1_000,
    "venue": 500,
    "volume": 50,
    "pages": 50,
    "doi": 300,
    "isbn": 50,
    "url": 2_000,
}


@dataclass(frozen=True, slots=True, kw_only=True)
class ReferenceData:
    """Los datos que se pueden editar. El texto original del documento no cambia."""

    title: str
    type: ReferenceType
    authors: tuple[str, ...] = ()
    year: int | None = None
    venue: str | None = None
    volume: str | None = None
    pages: str | None = None
    doi: str | None = None
    isbn: str | None = None
    url: str | None = None

    def __post_init__(self) -> None:
        for name, limit in FIELD_LIMITS.items():
            value = getattr(self, name)
            if value is not None:
                require_text(name, value, limit)
        require(len(self.authors) <= MAX_AUTHORS, "authors", f"admite hasta {MAX_AUTHORS}")
        for author in self.authors:
            require_text("authors", author, 300)
        require_positive("year", self.year)
        require(self.year is None or self.year <= MAX_YEAR, "year", "no es un año válido")
        require(
            self.url is None or self.url.startswith(("https://", "http://")),
            "url",
            "debe empezar con https:// o http://",
        )

    def apply_to(self, reference: Reference) -> Reference:
        return replace(
            reference,
            title=self.title,
            type=self.type,
            authors=self.authors,
            year=self.year,
            venue=self.venue,
            volume=self.volume,
            pages=self.pages,
            doi=self.doi,
            isbn=self.isbn,
            url=self.url,
        )


@dataclass(frozen=True, slots=True)
class CorrectExtraction:
    open_unit_of_work: UnitOfWorkFactory
    version_id: UUID
    owner_id: UUID

    def link(self, citation_id: UUID, reference_id: UUID, missing_key: str | None = None) -> None:
        with self._correcting() as work:
            citation = self._citation(work, citation_id)
            reference = self._reference(work, reference_id)
            if citation.dismissed_at or reference.dismissed_at:
                raise ConflictError("No se puede enlazar algo descartado")
            links = work.citations.list_references(citation_id)
            work.citations.update_many([citation.linked_by_user(missing_key, utc_now())])
            work.citations.remove_reference(citation_id, reference_id)
            work.citations.add_reference(
                CitationReference(
                    citation_id=citation_id,
                    reference_id=reference_id,
                    position=max((link.position for link in links), default=0) + 1,
                    origin=RecordOrigin.USER,
                )
            )

    def unlink(self, citation_id: UUID, reference_id: UUID) -> None:
        with self._correcting() as work:
            citation = self._citation(work, citation_id)
            if not work.citations.remove_reference(citation_id, reference_id):
                raise NotFoundError("La cita no está enlazada con esa referencia")
            work.citations.update_many([replace(citation, corrected_at=utc_now())])

    def dismiss_citation(self, citation_id: UUID) -> None:
        self._mark_citation(citation_id, utc_now())

    def restore_citation(self, citation_id: UUID) -> None:
        self._mark_citation(citation_id, None)

    def add_reference(self, data: ReferenceData) -> Reference:
        with self._correcting() as work:
            existing = work.references.list_by_document_version(self.version_id)
            if len(existing) >= MAX_REFERENCES:
                raise ConflictError("El documento ya tiene demasiadas referencias")
            key = reference_name(data.authors, data.year)
            reference = data.apply_to(
                Reference(
                    document_version_id=self.version_id,
                    position=max((item.position for item in existing), default=0) + 1,
                    key=unique_key(key, {item.key for item in existing}),
                    data_source=ReferenceDataSource.USER,
                    type=data.type,
                )
            )
            work.references.add(reference)
        return reference

    def edit_reference(self, reference_id: UUID, data: ReferenceData) -> Reference:
        with self._correcting() as work:
            current = self._reference(work, reference_id)
            reference = replace(data.apply_to(current), corrected_at=utc_now())
            work.references.update_many([reference])
        return reference

    def dismiss_reference(self, reference_id: UUID) -> None:
        self._mark_reference(reference_id, utc_now())

    def restore_reference(self, reference_id: UUID) -> None:
        self._mark_reference(reference_id, None)

    def _mark_citation(self, citation_id: UUID, dismissed_at: datetime | None) -> None:
        with self._correcting() as work:
            citation = self._citation(work, citation_id)
            work.citations.update_many([replace(citation, dismissed_at=dismissed_at)])

    def _mark_reference(self, reference_id: UUID, dismissed_at: datetime | None) -> None:
        with self._correcting() as work:
            reference = self._reference(work, reference_id)
            work.references.update_many([replace(reference, dismissed_at=dismissed_at)])

    @contextmanager
    def _correcting(self) -> Iterator[UnitOfWork]:
        with self.open_unit_of_work() as work:
            version = lock_document(work, self.version_id, self.owner_id)
            work.document_versions.update(version.corrected())
            yield work
            work.commit()

    def _citation(self, work: UnitOfWork, citation_id: UUID) -> Citation:
        citation = work.citations.get(self.version_id, citation_id)
        if citation is None:
            raise NotFoundError(CITATION_NOT_FOUND)
        return citation

    def _reference(self, work: UnitOfWork, reference_id: UUID) -> Reference:
        reference = work.references.get(self.version_id, reference_id)
        if reference is None:
            raise NotFoundError(REFERENCE_NOT_FOUND)
        return reference
