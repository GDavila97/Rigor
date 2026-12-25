"""Extensión vector, esquemas, tablas, índices y permisos del modelo de datos."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR
from sqlalchemy.dialects.postgresql import ENUM, INET, JSONB

revision = "0001"
down_revision: str | None = None
branch_labels = None
depends_on = None

EMBEDDING_DIMENSION = 768
EVAL_SCHEMA = "eval"
TIMESTAMPTZ = sa.DateTime(timezone=True)

MODEL_TYPE = ENUM("verifier", "embeddings", "reranker", "llm", name="model_type", create_type=False)
USER_ROLE = ENUM("admin", "member", name="user_role", create_type=False)
VERDICT_LABEL = ENUM(
    "supports",
    "partially_supports",
    "does_not_support",
    "contradicts",
    "inconclusive",
    name="verdict_label",
    create_type=False,
)
EXTERNAL_PROVIDER = ENUM("google", "github", name="external_provider", create_type=False)
PROJECT_STATUS = ENUM("active", "deleting", name="project_status", create_type=False)
DOCUMENT_FORMAT = ENUM("pdf", "docx", "latex", name="document_format", create_type=False)
ANALYSIS_LEVEL = ENUM("basic", "standard", "full", name="analysis_level", create_type=False)
DOCUMENT_STATUS = ENUM(
    "uploaded",
    "extracted",
    "confirmed",
    "analyzing",
    "completed",
    "failed",
    name="document_status",
    create_type=False,
)
JOB_TYPE = ENUM(
    "extraction",
    "resolution",
    "source_retrieval",
    "verification",
    "export",
    name="job_type",
    create_type=False,
)
JOB_STATUS = ENUM(
    "queued", "running", "completed", "failed", "cancelled", name="job_status", create_type=False
)
CITATION_STYLE = ENUM(
    "author_year",
    "numeric",
    "superscript",
    "latex",
    "footnote",
    name="citation_style",
    create_type=False,
)
REFERENCE_DATA_SOURCE = ENUM(
    "document", "reference_manager", "zotero", name="reference_data_source", create_type=False
)
REFERENCE_TYPE = ENUM(
    "article",
    "book",
    "chapter",
    "thesis",
    "report",
    "web",
    "dataset",
    "software",
    "other",
    name="reference_type",
    create_type=False,
)
REFERENCE_FILE_SOURCE = ENUM(
    "bibtex",
    "ris",
    "csl_json",
    "zotero",
    "docx_embedded",
    name="reference_file_source",
    create_type=False,
)
RESOLUTION_STATUS = ENUM(
    "found", "mismatched", "not_found", "unverifiable", name="resolution_status", create_type=False
)
BIBLIOGRAPHIC_PROVIDER = ENUM(
    "crossref",
    "openalex",
    "arxiv",
    "semantic_scholar",
    "openlibrary",
    name="bibliographic_provider",
    create_type=False,
)
RETRACTION_STATUS = ENUM(
    "none",
    "retracted",
    "corrected",
    "expression_of_concern",
    name="retraction_status",
    create_type=False,
)
EVIDENCE_LEVEL = ENUM("full_text", "abstract", "none", name="evidence_level", create_type=False)
SOURCE_ORIGIN = ENUM(
    "user_pdf",
    "zotero",
    "open_access",
    "reference_manager",
    "api_abstract",
    name="source_origin",
    create_type=False,
)
SPECIAL_CHECK_TYPE = ENUM("quotation", "figure", name="special_check_type", create_type=False)
SPECIAL_CHECK_RESULT = ENUM(
    "match", "mismatch", "not_found", name="special_check_result", create_type=False
)
REVIEW_TARGET_TYPE = ENUM(
    "verdict", "reference_resolution", "citation", name="review_target_type", create_type=False
)
REVIEW_STATUS = ENUM(
    "correct", "incorrect", "already_fixed", name="review_status", create_type=False
)

ENUMS = (
    MODEL_TYPE,
    USER_ROLE,
    VERDICT_LABEL,
    EXTERNAL_PROVIDER,
    PROJECT_STATUS,
    DOCUMENT_FORMAT,
    ANALYSIS_LEVEL,
    DOCUMENT_STATUS,
    JOB_TYPE,
    JOB_STATUS,
    CITATION_STYLE,
    REFERENCE_DATA_SOURCE,
    REFERENCE_TYPE,
    REFERENCE_FILE_SOURCE,
    RESOLUTION_STATUS,
    BIBLIOGRAPHIC_PROVIDER,
    RETRACTION_STATUS,
    EVIDENCE_LEVEL,
    SOURCE_ORIGIN,
    SPECIAL_CHECK_TYPE,
    SPECIAL_CHECK_RESULT,
    REVIEW_TARGET_TYPE,
    REVIEW_STATUS,
)

TABLES = (
    "eval.eval_dataset",
    "eval.test_document",
    "external_cache",
    "model_version",
    "setting",
    "shared_file",
    "user_account",
    "eval.eval_example",
    "eval.eval_run",
    "external_identity",
    "invitation",
    "project",
    "session",
    "document_version",
    "analysis_job",
    "citation",
    "reference",
    "reference_file",
    "citation_reference",
    "claim",
    "combined_verdict",
    "reference_resolution",
    "source_text",
    "passage",
    "special_check",
    "verdict",
    "user_review",
    "verdict_trace",
)

# Fuera del alcance de rigor_readonly: cuentas, credenciales y configuración.
RESTRICTED_TABLES = ("user_account", "external_identity", "invitation", "session", "setting")


def upgrade() -> None:
    # El script de roles ya la creó: hacerlo exige un superusuario.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute(f"CREATE SCHEMA {EVAL_SCHEMA}")
    op.execute(f"GRANT USAGE ON SCHEMA public, {EVAL_SCHEMA} TO rigor_app, rigor_readonly")
    # Las tablas de migraciones futuras también quedan disponibles para la app.
    op.execute(
        "ALTER DEFAULT PRIVILEGES GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO rigor_app"
    )
    for enum in ENUMS:
        enum.create(op.get_bind())
    create_tables()
    readable = ", ".join(table for table in TABLES if table not in RESTRICTED_TABLES)
    op.execute(f"GRANT SELECT ON {readable} TO rigor_readonly")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE {table}")
    for enum in ENUMS:
        enum.drop(op.get_bind())
    op.execute(
        "ALTER DEFAULT PRIVILEGES REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM rigor_app"
    )
    op.execute("REVOKE USAGE ON SCHEMA public FROM rigor_app, rigor_readonly")
    op.execute(f"DROP SCHEMA {EVAL_SCHEMA}")


def create_tables() -> None:
    op.create_table(
        "eval_dataset",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("language", sa.String(), nullable=False),
        sa.Column("origin", sa.String(), nullable=False),
        sa.Column("license", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_eval_dataset"),
        sa.UniqueConstraint("name", name="uq_eval_dataset_name"),
        schema=EVAL_SCHEMA,
    )
    op.create_table(
        "test_document",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("expected_answers", JSONB(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_test_document"),
        schema=EVAL_SCHEMA,
    )
    op.create_table(
        "external_cache",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("query_key", sa.String(), nullable=False),
        sa.Column("response", JSONB(), nullable=False),
        sa.Column("fetched_at", TIMESTAMPTZ, nullable=False),
        sa.Column("expires_at", TIMESTAMPTZ, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_external_cache"),
        sa.UniqueConstraint("provider", "query_key", name="uq_external_cache_provider_query_key"),
    )
    op.create_index("ix_external_cache_expires_at", "external_cache", ["expires_at"])
    op.create_table(
        "model_version",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("type", MODEL_TYPE, nullable=False),
        sa.Column("version", sa.String(), nullable=False),
        sa.Column("path", sa.String(), nullable=True),
        sa.Column("metrics", JSONB(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_model_version"),
        sa.UniqueConstraint("type", "name", "version", name="uq_model_version_type_name_version"),
    )
    op.create_table(
        "setting",
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("value", JSONB(), nullable=False),
        sa.PrimaryKeyConstraint("key", name="pk_setting"),
    )
    op.create_table(
        "shared_file",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("file_path", sa.String(), nullable=False),
        sa.Column("use_count", sa.Integer(), nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.CheckConstraint("use_count >= 0", name="ck_shared_file_use_count_not_negative"),
        sa.PrimaryKeyConstraint("id", name="pk_shared_file"),
        sa.UniqueConstraint("file_path", name="uq_shared_file_file_path"),
        sa.UniqueConstraint("sha256", name="uq_shared_file_sha256"),
    )
    op.create_table(
        "user_account",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=True),
        sa.Column("role", USER_ROLE, nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.Column("last_access_at", TIMESTAMPTZ, nullable=True),
        sa.CheckConstraint("email = lower(email)", name="ck_user_account_email_lowercase"),
        sa.PrimaryKeyConstraint("id", name="pk_user_account"),
        sa.UniqueConstraint("email", name="uq_user_account_email"),
    )
    op.create_table(
        "eval_example",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("claim", sa.String(), nullable=False),
        sa.Column("passage", sa.String(), nullable=False),
        sa.Column("expected_label", VERDICT_LABEL, nullable=False),
        sa.Column("annotator", sa.String(), nullable=True),
        sa.Column("notes", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["eval.eval_dataset.id"],
            name="fk_eval_example_dataset_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_eval_example"),
        schema=EVAL_SCHEMA,
    )
    op.create_index(
        "ix_eval_example_dataset_id", "eval_example", ["dataset_id"], schema=EVAL_SCHEMA
    )
    op.create_table(
        "eval_run",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("model_version_id", sa.Uuid(), nullable=False),
        sa.Column("metrics", JSONB(), nullable=False),
        sa.Column("ran_at", TIMESTAMPTZ, nullable=False),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["eval.eval_dataset.id"],
            name="fk_eval_run_dataset_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["model_version_id"],
            ["model_version.id"],
            name="fk_eval_run_model_version_id",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_eval_run"),
        schema=EVAL_SCHEMA,
    )
    op.create_index("ix_eval_run_dataset_id", "eval_run", ["dataset_id"], schema=EVAL_SCHEMA)
    op.create_index(
        "ix_eval_run_model_version_id", "eval_run", ["model_version_id"], schema=EVAL_SCHEMA
    )
    op.create_table(
        "external_identity",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", EXTERNAL_PROVIDER, nullable=False),
        sa.Column("provider_user_id", sa.String(), nullable=False),
        sa.Column("email_verified", sa.Boolean(), nullable=False),
        sa.Column("linked_at", TIMESTAMPTZ, nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_account.id"],
            name="fk_external_identity_user_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_external_identity"),
        sa.UniqueConstraint(
            "provider", "provider_user_id", name="uq_external_identity_provider_provider_user_id"
        ),
    )
    op.create_index("ix_external_identity_user_id", "external_identity", ["user_id"])
    op.create_table(
        "invitation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("role", USER_ROLE, nullable=False),
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("expires_at", TIMESTAMPTZ, nullable=False),
        sa.Column("used_at", TIMESTAMPTZ, nullable=True),
        sa.ForeignKeyConstraint(
            ["created_by"], ["user_account.id"], name="fk_invitation_created_by", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_invitation"),
        sa.UniqueConstraint("token_hash", name="uq_invitation_token_hash"),
    )
    op.create_index("ix_invitation_created_by", "invitation", ["created_by"])
    op.create_table(
        "project",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("status", PROJECT_STATUS, nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.Column("updated_at", TIMESTAMPTZ, nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["user_account.id"], name="fk_project_owner_id", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_project"),
    )
    op.create_index("ix_project_owner_id", "project", ["owner_id"])
    op.create_table(
        "session",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("expires_at", TIMESTAMPTZ, nullable=False),
        sa.Column("ip", INET(), nullable=True),
        sa.Column("user_agent", sa.String(), nullable=True),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["user_account.id"], name="fk_session_user_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_session"),
        sa.UniqueConstraint("token_hash", name="uq_session_token_hash"),
    )
    op.create_index("ix_session_user_id", "session", ["user_id"])
    op.create_table(
        "document_version",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("file_name", sa.String(), nullable=False),
        sa.Column("format", DOCUMENT_FORMAT, nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("file_path", sa.String(), nullable=False),
        sa.Column("analysis_level", ANALYSIS_LEVEL, nullable=False),
        sa.Column("status", DOCUMENT_STATUS, nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.CheckConstraint("number >= 1", name="ck_document_version_number_positive"),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["project.id"],
            name="fk_document_version_project_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_document_version"),
        sa.UniqueConstraint("project_id", "number", name="uq_document_version_project_id_number"),
    )
    op.create_table(
        "analysis_job",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("queue_job_id", sa.BigInteger(), nullable=True),
        sa.Column("type", JOB_TYPE, nullable=False),
        sa.Column("status", JOB_STATUS, nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("checkpoint", JSONB(), nullable=False),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("started_at", TIMESTAMPTZ, nullable=True),
        sa.Column("finished_at", TIMESTAMPTZ, nullable=True),
        sa.CheckConstraint("progress BETWEEN 0 AND 100", name="ck_analysis_job_progress_range"),
        sa.ForeignKeyConstraint(
            ["document_version_id"],
            ["document_version.id"],
            name="fk_analysis_job_document_version_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_analysis_job"),
        sa.UniqueConstraint("queue_job_id", name="uq_analysis_job_queue_job_id"),
    )
    op.create_index("ix_analysis_job_document_version_id", "analysis_job", ["document_version_id"])
    op.create_index("ix_analysis_job_status_started_at", "analysis_job", ["status", "started_at"])
    op.create_table(
        "citation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("paragraph", sa.Integer(), nullable=True),
        sa.Column("start_offset", sa.Integer(), nullable=False),
        sa.Column("end_offset", sa.Integer(), nullable=False),
        sa.Column("sentence", sa.String(), nullable=False),
        sa.Column("marker", sa.String(), nullable=False),
        sa.Column("style", CITATION_STYLE, nullable=False),
        sa.Column(
            "is_quotation",
            sa.Boolean(),
            sa.Computed("quoted_text IS NOT NULL", persisted=True),
            nullable=False,
        ),
        sa.Column("quoted_text", sa.String(), nullable=True),
        sa.Column("cited_page", sa.String(), nullable=True),
        sa.CheckConstraint("page >= 1", name="ck_citation_page_positive"),
        sa.CheckConstraint("paragraph >= 1", name="ck_citation_paragraph_positive"),
        sa.CheckConstraint(
            "start_offset >= 0 AND end_offset > start_offset", name="ck_citation_span_valid"
        ),
        sa.ForeignKeyConstraint(
            ["document_version_id"],
            ["document_version.id"],
            name="fk_citation_document_version_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_citation"),
    )
    op.create_index(
        "ix_citation_document_version_id_page", "citation", ["document_version_id", "page"]
    )
    op.create_table(
        "reference",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("original_text", sa.String(), nullable=True),
        sa.Column("data_source", REFERENCE_DATA_SOURCE, nullable=False),
        sa.Column("title", sa.String(), nullable=True),
        sa.Column("authors", JSONB(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("venue", sa.String(), nullable=True),
        sa.Column("volume", sa.String(), nullable=True),
        sa.Column("pages", sa.String(), nullable=True),
        sa.Column("doi", sa.String(), nullable=True),
        sa.Column("isbn", sa.String(), nullable=True),
        sa.Column("url", sa.String(), nullable=True),
        sa.Column("abstract", sa.String(), nullable=True),
        sa.Column("type", REFERENCE_TYPE, nullable=False),
        sa.ForeignKeyConstraint(
            ["document_version_id"],
            ["document_version.id"],
            name="fk_reference_document_version_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_reference"),
    )
    op.create_index("ix_reference_document_version_id", "reference", ["document_version_id"])
    op.create_index("ix_reference_doi", "reference", ["doi"])
    op.create_table(
        "reference_file",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("source", REFERENCE_FILE_SOURCE, nullable=False),
        sa.Column("file_path", sa.String(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.ForeignKeyConstraint(
            ["document_version_id"],
            ["document_version.id"],
            name="fk_reference_file_document_version_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_reference_file"),
    )
    op.create_index(
        "ix_reference_file_document_version_id", "reference_file", ["document_version_id"]
    )
    op.create_table(
        "citation_reference",
        sa.Column("citation_id", sa.Uuid(), nullable=False),
        sa.Column("reference_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint("position >= 1", name="ck_citation_reference_position_positive"),
        sa.ForeignKeyConstraint(
            ["citation_id"],
            ["citation.id"],
            name="fk_citation_reference_citation_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reference_id"],
            ["reference.id"],
            name="fk_citation_reference_reference_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("citation_id", "reference_id", name="pk_citation_reference"),
        sa.UniqueConstraint(
            "citation_id", "position", name="uq_citation_reference_citation_id_position"
        ),
    )
    op.create_index("ix_citation_reference_reference_id", "citation_reference", ["reference_id"])
    op.create_table(
        "claim",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("citation_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("figures", JSONB(), nullable=False),
        sa.CheckConstraint("position >= 1", name="ck_claim_position_positive"),
        sa.ForeignKeyConstraint(
            ["citation_id"], ["citation.id"], name="fk_claim_citation_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_claim"),
        sa.UniqueConstraint("citation_id", "position", name="uq_claim_citation_id_position"),
    )
    op.create_table(
        "combined_verdict",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("citation_id", sa.Uuid(), nullable=False),
        sa.Column("label", VERDICT_LABEL, nullable=False),
        sa.Column("rule", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["citation_id"],
            ["citation.id"],
            name="fk_combined_verdict_citation_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_combined_verdict"),
        sa.UniqueConstraint("citation_id", name="uq_combined_verdict_citation_id"),
    )
    op.create_table(
        "reference_resolution",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("reference_id", sa.Uuid(), nullable=False),
        sa.Column("status", RESOLUTION_STATUS, nullable=False),
        sa.Column("provider", BIBLIOGRAPHIC_PROVIDER, nullable=True),
        sa.Column("external_id", sa.String(), nullable=True),
        sa.Column("match_score", sa.Double(), nullable=True),
        sa.Column("found_record", JSONB(), nullable=True),
        sa.Column("differences", JSONB(), nullable=False),
        sa.Column("retraction_status", RETRACTION_STATUS, nullable=False),
        sa.Column("retraction_date", sa.Date(), nullable=True),
        sa.Column("published_version_doi", sa.String(), nullable=True),
        sa.Column("resolved_at", TIMESTAMPTZ, nullable=False),
        sa.CheckConstraint(
            "provider IS NOT NULL OR status IN ('not_found', 'unverifiable')",
            name="ck_reference_resolution_provider_when_located",
        ),
        sa.CheckConstraint(
            "match_score BETWEEN 0 AND 1", name="ck_reference_resolution_match_score_range"
        ),
        sa.ForeignKeyConstraint(
            ["reference_id"],
            ["reference.id"],
            name="fk_reference_resolution_reference_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_reference_resolution"),
        sa.UniqueConstraint("reference_id", name="uq_reference_resolution_reference_id"),
    )
    op.create_table(
        "source_text",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("reference_id", sa.Uuid(), nullable=False),
        sa.Column("shared_file_id", sa.Uuid(), nullable=True),
        sa.Column("level", EVIDENCE_LEVEL, nullable=False),
        sa.Column("source", SOURCE_ORIGIN, nullable=True),
        sa.Column("origin_url", sa.String(), nullable=True),
        sa.Column("file_path", sa.String(), nullable=True),
        sa.Column("extracted_text_path", sa.String(), nullable=True),
        sa.Column("sha256", sa.String(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("language", sa.String(), nullable=True),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.CheckConstraint(
            "(source IS NULL) = (level = 'none')", name="ck_source_text_source_when_available"
        ),
        sa.CheckConstraint(
            "shared_file_id IS NULL OR source = 'open_access'",
            name="ck_source_text_only_open_access_is_shared",
        ),
        sa.CheckConstraint("page_count >= 1", name="ck_source_text_page_count_positive"),
        sa.ForeignKeyConstraint(
            ["reference_id"],
            ["reference.id"],
            name="fk_source_text_reference_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["shared_file_id"],
            ["shared_file.id"],
            name="fk_source_text_shared_file_id",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_source_text"),
    )
    op.create_index("ix_source_text_reference_id", "source_text", ["reference_id"])
    op.create_index("ix_source_text_shared_file_id", "source_text", ["shared_file_id"])
    op.create_table(
        "passage",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_text_id", sa.Uuid(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("start_offset", sa.Integer(), nullable=False),
        sa.Column("end_offset", sa.Integer(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("embedding", VECTOR(EMBEDDING_DIMENSION), nullable=True),
        sa.Column("embedding_model_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "(embedding IS NULL) = (embedding_model_id IS NULL)",
            name="ck_passage_embedding_has_model",
        ),
        sa.CheckConstraint("page >= 1", name="ck_passage_page_positive"),
        sa.CheckConstraint(
            "start_offset >= 0 AND end_offset > start_offset", name="ck_passage_span_valid"
        ),
        sa.ForeignKeyConstraint(
            ["embedding_model_id"],
            ["model_version.id"],
            name="fk_passage_embedding_model_id",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_text_id"],
            ["source_text.id"],
            name="fk_passage_source_text_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_passage"),
    )
    op.create_index(
        "ix_passage_embedding",
        "passage",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.create_index("ix_passage_embedding_model_id", "passage", ["embedding_model_id"])
    op.create_index("ix_passage_source_text_id", "passage", ["source_text_id"])
    op.create_table(
        "special_check",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("type", SPECIAL_CHECK_TYPE, nullable=False),
        sa.Column("expected", sa.String(), nullable=False),
        sa.Column("found", sa.String(), nullable=True),
        sa.Column("result", SPECIAL_CHECK_RESULT, nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "(found IS NULL) = (result = 'not_found')", name="ck_special_check_found_matches_result"
        ),
        sa.CheckConstraint("page >= 1", name="ck_special_check_page_positive"),
        sa.ForeignKeyConstraint(
            ["claim_id"], ["claim.id"], name="fk_special_check_claim_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_special_check"),
    )
    op.create_index("ix_special_check_claim_id", "special_check", ["claim_id"])
    op.create_table(
        "verdict",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("reference_id", sa.Uuid(), nullable=False),
        sa.Column("label", VERDICT_LABEL, nullable=False),
        sa.Column("confidence", sa.Double(), nullable=False),
        sa.Column("evidence_passage_id", sa.Uuid(), nullable=True),
        sa.Column("evidence_level", EVIDENCE_LEVEL, nullable=False),
        sa.Column("explanation", sa.String(), nullable=True),
        sa.Column("model_version_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.CheckConstraint("confidence BETWEEN 0 AND 1", name="ck_verdict_confidence_range"),
        sa.ForeignKeyConstraint(
            ["claim_id"], ["claim.id"], name="fk_verdict_claim_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["evidence_passage_id"],
            ["passage.id"],
            name="fk_verdict_evidence_passage_id",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["model_version_id"],
            ["model_version.id"],
            name="fk_verdict_model_version_id",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reference_id"], ["reference.id"], name="fk_verdict_reference_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_verdict"),
        sa.UniqueConstraint("claim_id", "reference_id", name="uq_verdict_claim_id_reference_id"),
    )
    op.create_index("ix_verdict_evidence_level", "verdict", ["evidence_level"])
    op.create_index("ix_verdict_evidence_passage_id", "verdict", ["evidence_passage_id"])
    op.create_index("ix_verdict_label", "verdict", ["label"])
    op.create_index("ix_verdict_model_version_id", "verdict", ["model_version_id"])
    op.create_index("ix_verdict_reference_id", "verdict", ["reference_id"])
    op.create_table(
        "user_review",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "target_type",
            REVIEW_TARGET_TYPE,
            sa.Computed(
                "CASE WHEN verdict_id IS NOT NULL THEN 'verdict'::review_target_type"
                " WHEN citation_id IS NOT NULL THEN 'citation'::review_target_type"
                " ELSE 'reference_resolution'::review_target_type END",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.Column("verdict_id", sa.Uuid(), nullable=True),
        sa.Column("reference_resolution_id", sa.Uuid(), nullable=True),
        sa.Column("citation_id", sa.Uuid(), nullable=True),
        sa.Column("status", REVIEW_STATUS, nullable=False),
        sa.Column("corrected_label", VERDICT_LABEL, nullable=True),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column("allows_training", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.CheckConstraint(
            "num_nonnulls(verdict_id, reference_resolution_id, citation_id) = 1",
            name="ck_user_review_exactly_one_target",
        ),
        sa.ForeignKeyConstraint(
            ["citation_id"], ["citation.id"], name="fk_user_review_citation_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["reference_resolution_id"],
            ["reference_resolution.id"],
            name="fk_user_review_reference_resolution_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["user_account.id"], name="fk_user_review_user_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["verdict_id"], ["verdict.id"], name="fk_user_review_verdict_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_review"),
    )
    op.create_index("ix_user_review_citation_id", "user_review", ["citation_id"])
    op.create_index(
        "ix_user_review_reference_resolution_id", "user_review", ["reference_resolution_id"]
    )
    op.create_index("ix_user_review_user_id", "user_review", ["user_id"])
    op.create_index("ix_user_review_verdict_id", "user_review", ["verdict_id"])
    op.create_table(
        "verdict_trace",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("verdict_id", sa.Uuid(), nullable=False),
        sa.Column("steps", JSONB(), nullable=False),
        sa.Column("candidates", JSONB(), nullable=False),
        sa.Column("internals_path", sa.String(), nullable=True),
        sa.Column("layer_summary", JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            ["verdict_id"], ["verdict.id"], name="fk_verdict_trace_verdict_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_verdict_trace"),
        sa.UniqueConstraint("verdict_id", name="uq_verdict_trace_verdict_id"),
    )
