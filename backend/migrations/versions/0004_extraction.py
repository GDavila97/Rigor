"""Texto extraído, confianza y origen de los enlaces, y correcciones del usuario."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision: str | None = "0003"
branch_labels = None
depends_on = None

TIMESTAMP = sa.DateTime(timezone=True)
ORIGIN = postgresql.ENUM("extraction", "user", name="record_origin", create_type=False)
EMPTY_LIST = sa.text("'[]'::jsonb")


def upgrade() -> None:
    ORIGIN.create(op.get_bind())
    op.add_column("document_version", sa.Column("extracted_text_path", sa.String()))
    _add_filled("document_version", "extraction_warnings", postgresql.JSONB(), EMPTY_LIST)

    _add_filled("reference", "position", sa.Integer(), sa.text("1"))
    op.execute(
        "UPDATE reference SET position = numbered.position FROM ("
        "SELECT id, row_number() OVER (PARTITION BY document_version_id ORDER BY key, id)"
        " AS position FROM reference) AS numbered WHERE numbered.id = reference.id"
    )
    op.execute("ALTER TYPE reference_data_source ADD VALUE 'user'")
    op.create_check_constraint("position_positive", "reference", "position >= 1")
    op.create_unique_constraint(
        "uq_reference_document_version_id_key",
        "reference",
        ["document_version_id", "key"],
        deferrable=True,
        initially="DEFERRED",
    )
    # La restricción anterior ya incluye un índice que empieza por esta columna.
    op.drop_index("ix_reference_document_version_id", "reference")

    _add_filled("citation", "missing_keys", postgresql.JSONB(), EMPTY_LIST)
    for table in ("citation", "reference"):
        op.add_column(table, sa.Column("corrected_at", TIMESTAMP))
        op.add_column(table, sa.Column("dismissed_at", TIMESTAMP))

    _add_filled("citation_reference", "confidence", sa.Float(), sa.text("1"))
    _add_filled("citation_reference", "origin", ORIGIN, sa.text("'extraction'"))
    op.create_check_constraint(
        "confidence_range", "citation_reference", "confidence BETWEEN 0 AND 1"
    )


def downgrade() -> None:
    op.drop_column("citation_reference", "origin")
    op.drop_column("citation_reference", "confidence")
    for table in ("reference", "citation"):
        op.drop_column(table, "dismissed_at")
        op.drop_column(table, "corrected_at")
    op.drop_column("citation", "missing_keys")
    op.create_index("ix_reference_document_version_id", "reference", ["document_version_id"])
    op.drop_constraint("uq_reference_document_version_id_key", "reference")
    _remove_user_data_source()
    op.drop_column("reference", "position")
    op.drop_column("document_version", "extraction_warnings")
    op.drop_column("document_version", "extracted_text_path")
    ORIGIN.drop(op.get_bind())


def _remove_user_data_source() -> None:
    """PostgreSQL no permite quitar un valor de un tipo: hay que crearlo de nuevo."""
    op.execute("UPDATE reference SET data_source = 'document' WHERE data_source = 'user'")
    op.execute("ALTER TYPE reference_data_source RENAME TO previous_data_source")
    op.execute(
        "CREATE TYPE reference_data_source AS ENUM ('document', 'reference_manager', 'zotero')"
    )
    op.execute(
        "ALTER TABLE reference ALTER COLUMN data_source TYPE reference_data_source"
        " USING data_source::text::reference_data_source"
    )
    op.execute("DROP TYPE previous_data_source")


def _add_filled[T](
    table: str, name: str, column_type: sa.types.TypeEngine[T], value: sa.TextClause
) -> None:
    """Columna obligatoria: las filas que ya existen reciben `value` y las nuevas lo exigen."""
    op.add_column(table, sa.Column(name, column_type, nullable=False, server_default=value))
    op.alter_column(table, name, server_default=None)
