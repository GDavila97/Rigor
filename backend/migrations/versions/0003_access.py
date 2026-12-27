"""Desactivación de cuentas, actividad de sesiones, revocación, restablecimiento y bloqueo."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision: str | None = "0002"
branch_labels = None
depends_on = None

TIMESTAMP = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.add_column("user_account", sa.Column("disabled_at", TIMESTAMP, nullable=True))
    op.add_column("invitation", sa.Column("revoked_at", TIMESTAMP, nullable=True))
    op.create_index(
        "uq_invitation_open_email",
        "invitation",
        ["email"],
        unique=True,
        postgresql_where=sa.text("used_at IS NULL AND revoked_at IS NULL"),
    )
    op.add_column("session", sa.Column("last_seen_at", TIMESTAMP, nullable=True))
    op.execute("UPDATE session SET last_seen_at = created_at")
    op.alter_column("session", "last_seen_at", nullable=False)

    op.create_table(
        "password_reset",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("expires_at", TIMESTAMP, nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["user_account.id"], name="fk_password_reset_user_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_password_reset"),
        sa.UniqueConstraint("token_hash", name="uq_password_reset_token_hash"),
        sa.UniqueConstraint("user_id", name="uq_password_reset_user_id"),
    )
    op.create_table(
        "login_throttle",
        sa.Column("key_hash", sa.String(), nullable=False),
        sa.Column("failed_attempts", sa.Integer(), nullable=False),
        sa.Column("last_attempt_at", TIMESTAMP, nullable=False),
        sa.Column("locked_until", TIMESTAMP, nullable=True),
        sa.PrimaryKeyConstraint("key_hash", name="pk_login_throttle"),
    )


def downgrade() -> None:
    op.drop_table("login_throttle")
    op.drop_table("password_reset")
    op.drop_column("session", "last_seen_at")
    op.drop_index("uq_invitation_open_email", "invitation")
    op.drop_column("invitation", "revoked_at")
    op.drop_column("user_account", "disabled_at")
