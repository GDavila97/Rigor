from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from rigor.adapters.postgres.tables.bibliography import ReferenceRow
from rigor.adapters.postgres.tables.projects import DocumentVersionRow
from rigor.adapters.postgres.tables.sources import PassageRow, SharedFileRow, SourceTextRow
from rigor.domain.sources import Passage, PassageMatch, SharedFile, SourceText
from rigor.domain.values import Sha256, StoragePath, TextSpan


class PostgresSourceTextRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, source_text: SourceText) -> None:
        extracted = source_text.extracted_text_path
        self._session.add(
            SourceTextRow(
                id=source_text.id,
                reference_id=source_text.reference_id,
                shared_file_id=source_text.shared_file_id,
                level=source_text.level,
                source=source_text.source,
                origin_url=source_text.origin_url,
                file_path=source_text.file_path.value if source_text.file_path else None,
                extracted_text_path=extracted.value if extracted else None,
                sha256=source_text.sha256.value if source_text.sha256 else None,
                page_count=source_text.page_count,
                language=source_text.language,
                created_at=source_text.created_at,
            )
        )
        self._session.flush()

    def get(self, source_text_id: UUID) -> SourceText | None:
        row = self._session.get(SourceTextRow, source_text_id)
        return _to_source_text(row) if row else None

    def delete(self, source_text_id: UUID) -> SourceText | None:
        row = self._session.scalar(
            delete(SourceTextRow).where(SourceTextRow.id == source_text_id).returning(SourceTextRow)
        )
        return _to_source_text(row) if row else None

    def add_passages(self, passages: Sequence[Passage]) -> None:
        self._session.add_all(
            PassageRow(
                id=passage.id,
                source_text_id=passage.source_text_id,
                page=passage.page,
                start_offset=passage.span.start,
                end_offset=passage.span.end,
                text=passage.text,
                embedding=list(passage.embedding) if passage.embedding else None,
                embedding_model_id=passage.embedding_model_id,
            )
            for passage in passages
        )
        self._session.flush()

    def search_passages(
        self,
        embedding: Sequence[float],
        source_text_ids: Sequence[UUID],
        limit: int,
        max_distance: float | None = None,
    ) -> list[PassageMatch]:
        distance = PassageRow.embedding.cosine_distance(list(embedding)).label("distance")
        # MATERIALIZED separa el filtro por distancia del recorrido del índice: ver ADR-0001.
        nearest = (
            select(PassageRow, distance)
            .where(
                PassageRow.source_text_id.in_(source_text_ids), PassageRow.embedding.is_not(None)
            )
            .order_by(distance)
            .limit(limit)
            .cte("nearest")
            .prefix_with("MATERIALIZED", dialect="postgresql")
        )
        passage = aliased(PassageRow, nearest)
        query = select(passage, nearest.c.distance).order_by(nearest.c.distance, nearest.c.id)
        if max_distance is not None:
            query = query.where(nearest.c.distance <= max_distance)
        return [
            PassageMatch(passage=_to_passage(row), distance=value)
            for row, value in self._session.execute(query)
        ]


class PostgresSharedFileRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def acquire(self, candidate: SharedFile) -> SharedFile:
        # Una sola sentencia: dos descargas simultáneas del mismo archivo no se pisan.
        statement = (
            insert(SharedFileRow)
            .values(
                id=candidate.id,
                sha256=candidate.sha256.value,
                file_path=candidate.file_path.value,
                use_count=1,
                created_at=candidate.created_at,
            )
            .on_conflict_do_update(
                index_elements=[SharedFileRow.sha256],
                set_={"use_count": SharedFileRow.use_count + 1},
            )
            .returning(SharedFileRow)
        )
        row = self._session.scalars(statement, execution_options={"populate_existing": True}).one()
        return _to_shared_file(row)

    def release(self, shared_file_id: UUID) -> SharedFile | None:
        return self._release(shared_file_id, uses=1)

    def release_by_project(self, project_id: UUID) -> list[SharedFile]:
        uses = self._session.execute(
            select(SourceTextRow.shared_file_id, func.count())
            .join(ReferenceRow, ReferenceRow.id == SourceTextRow.reference_id)
            .join(DocumentVersionRow, DocumentVersionRow.id == ReferenceRow.document_version_id)
            .where(
                DocumentVersionRow.project_id == project_id,
                SourceTextRow.shared_file_id.is_not(None),
            )
            .group_by(SourceTextRow.shared_file_id)
            # El mismo orden en todas las transacciones evita bloqueos mutuos.
            .order_by(SourceTextRow.shared_file_id)
        ).all()
        # Las filas que apuntan al archivo se borran antes: su llave foránea lo protege.
        self._session.execute(
            delete(SourceTextRow).where(
                SourceTextRow.shared_file_id.is_not(None),
                SourceTextRow.reference_id.in_(
                    select(ReferenceRow.id)
                    .join(
                        DocumentVersionRow,
                        DocumentVersionRow.id == ReferenceRow.document_version_id,
                    )
                    .where(DocumentVersionRow.project_id == project_id)
                ),
            ),
            execution_options={"synchronize_session": False},
        )
        released = [
            self._release(shared_file_id, count) for shared_file_id, count in uses if shared_file_id
        ]
        return [file for file in released if file is not None]

    def _release(self, shared_file_id: UUID, uses: int) -> SharedFile | None:
        row = self._session.scalars(
            update(SharedFileRow)
            .where(SharedFileRow.id == shared_file_id)
            .values(use_count=SharedFileRow.use_count - uses)
            .returning(SharedFileRow),
            execution_options={"populate_existing": True},
        ).one()
        if row.use_count > 0:
            return None
        released = _to_shared_file(row)
        self._session.execute(delete(SharedFileRow).where(SharedFileRow.id == shared_file_id))
        return released


def _to_source_text(row: SourceTextRow) -> SourceText:
    return SourceText(
        id=row.id,
        reference_id=row.reference_id,
        shared_file_id=row.shared_file_id,
        level=row.level,
        source=row.source,
        origin_url=row.origin_url,
        file_path=StoragePath(row.file_path) if row.file_path else None,
        extracted_text_path=(
            StoragePath(row.extracted_text_path) if row.extracted_text_path else None
        ),
        sha256=Sha256(row.sha256) if row.sha256 else None,
        page_count=row.page_count,
        language=row.language,
        created_at=row.created_at,
    )


def _to_passage(row: PassageRow) -> Passage:
    return Passage(
        id=row.id,
        source_text_id=row.source_text_id,
        page=row.page,
        span=TextSpan(row.start_offset, row.end_offset),
        text=row.text,
        embedding=tuple(row.embedding) if row.embedding else None,
        embedding_model_id=row.embedding_model_id,
    )


def _to_shared_file(row: SharedFileRow) -> SharedFile:
    return SharedFile(
        id=row.id,
        sha256=Sha256(row.sha256),
        file_path=StoragePath(row.file_path),
        use_count=row.use_count,
        created_at=row.created_at,
    )
