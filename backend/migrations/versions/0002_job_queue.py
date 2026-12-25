"""Cola de trabajos de Procrastinate, en su propio esquema."""

from contextlib import closing
from pathlib import Path

from alembic import op

revision = "0002"
down_revision: str | None = "0001"
branch_labels = None
depends_on = None

QUEUE_SCHEMA = "procrastinate"
SCHEMA_FILE = Path(__file__).parents[1] / "sql" / "procrastinate_3.12.0.sql"


def upgrade() -> None:
    op.execute(f"CREATE SCHEMA {QUEUE_SCHEMA}")
    op.execute(f"GRANT USAGE ON SCHEMA {QUEUE_SCHEMA} TO rigor_app")
    op.execute(f"SET LOCAL search_path TO {QUEUE_SCHEMA}")
    # El cursor directo evita que los % del archivo se lean como parámetros.
    with closing(op.get_bind().connection.cursor()) as cursor:
        cursor.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    op.execute("SET LOCAL search_path TO DEFAULT")
    op.execute(f"GRANT USAGE ON ALL SEQUENCES IN SCHEMA {QUEUE_SCHEMA} TO rigor_app")


def downgrade() -> None:
    op.execute(f"DROP SCHEMA {QUEUE_SCHEMA} CASCADE")
