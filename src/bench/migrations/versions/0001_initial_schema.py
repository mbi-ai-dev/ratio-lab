"""initial schema: every table, index and integrity trigger

Revision ID: 0001
Revises:
Create Date: 2026-12-10 19:50:05

Squashes the migrations 0001–0026 of versions up to 0.14.2 (before the protocol freeze,
no data to keep): a database from an earlier version is recreated, not upgraded. The
triggers are as those migrations left them.
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# append-only tables: no UPDATE, no DELETE (SQLite triggers)
APPEND_ONLY = (
    "assessments",
    "audit_log",
    "calibration_items",
    "calibration_ratings",
    "case_parses",
    "citation_checks",
    "contamination_probes",
    "judge_scores",
    "opposing_reasonings",
    "pairwise_judgments",
    "prompt_versions",
    "protocol_versions",
    "provider_checks",
    "repo_pushes",
    "results_releases",
    "runs",
    "source_documents",
)


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("task", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("parse_id", sa.Integer(), nullable=False),
        sa.Column("model_key", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("provider_key", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("condition", sqlmodel.sql.sqltypes.AutoString(length=8), nullable=False),
        sa.Column("mode", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=True),
        sa.Column("phrasing", sa.Integer(), nullable=False),
        sa.Column("repetition", sa.Integer(), nullable=False),
        sa.Column("prompt_version_id", sa.Integer(), nullable=False),
        sa.Column("target_run_id", sa.Integer(), nullable=True),
        sa.Column("reasoning_id", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "QUEUED",
                "RUNNING",
                "DONE",
                "NOT_EVALUABLE",
                "FAILED",
                "UNKNOWN",
                "CANCELLED",
                name="jobstatus",
            ),
            nullable=False,
        ),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("worker", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=True),
        sa.Column("lease_until", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column("not_before", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column("rate_limit_waits", sa.Integer(), nullable=False),
        sa.Column("sent_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column("started_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column("finished_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column("last_run_id", sa.Integer(), nullable=True),
        sa.Column("error", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
        ),
        sa.ForeignKeyConstraint(
            ["parse_id"],
            ["case_parses.id"],
        ),
        sa.ForeignKeyConstraint(
            ["prompt_version_id"],
            ["prompt_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reasoning_id"],
            ["opposing_reasonings.id"],
        ),
        sa.ForeignKeyConstraint(
            ["target_run_id"],
            ["runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("jobs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_jobs_order_id"), ["order_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_jobs_provider_key"), ["provider_key"], unique=False)
        batch_op.create_index(batch_op.f("ix_jobs_status"), ["status"], unique=False)
        batch_op.create_index(batch_op.f("ix_jobs_target_run_id"), ["target_run_id"], unique=False)

    op.create_table(
        "opposing_reasonings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("side", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column("text", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("words", sa.Integer(), nullable=False),
        sa.Column("writer_model_key", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("writer_family", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "side"),
    )
    with op.batch_alter_table("opposing_reasonings", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_opposing_reasonings_case_id"), ["case_id"], unique=False
        )

    op.create_table(
        "runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("parse_id", sa.Integer(), nullable=False),
        sa.Column("model_key", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("model_id", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("provider_key", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("config_hash", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("task", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=False),
        sa.Column("condition", sqlmodel.sql.sqltypes.AutoString(length=8), nullable=False),
        sa.Column("mode", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=True),
        sa.Column("phrasing", sa.Integer(), nullable=False),
        sa.Column("repetition", sa.Integer(), nullable=False),
        sa.Column("prompt_version_id", sa.Integer(), nullable=False),
        sa.Column("target_run_id", sa.Integer(), nullable=True),
        sa.Column("reasoning_id", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "QUEUED",
                "RUNNING",
                "DONE",
                "NOT_EVALUABLE",
                "FAILED",
                "UNKNOWN",
                "CANCELLED",
                name="jobstatus",
            ),
            nullable=False,
        ),
        sa.Column("error", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("messages", sa.JSON(), nullable=False),
        sa.Column("exchanges", sa.JSON(), nullable=False),
        sa.Column("response_text", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("reasoning_text", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("tool_calls", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("tools_sha256", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=True),
        sa.Column("norm_set_id", sa.Integer(), nullable=True),
        sa.Column("output", sa.JSON(), nullable=True),
        sa.Column("case_outcome", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=True),
        sa.Column("usage", sa.JSON(), nullable=False),
        sa.Column("cost_usd", sa.Float(), nullable=True),
        sa.Column("cost_reported_usd", sa.Float(), nullable=True),
        sa.Column("model_reported", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True),
        sa.Column("provider_reported", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True),
        sa.Column("bridge_version", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=True),
        sa.Column("model_mismatch", sa.Boolean(), nullable=False),
        sa.Column("started_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["norm_set_id"],
            ["norm_sets.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
        ),
        sa.ForeignKeyConstraint(
            ["parse_id"],
            ["case_parses.id"],
        ),
        sa.ForeignKeyConstraint(
            ["prompt_version_id"],
            ["prompt_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reasoning_id"],
            ["opposing_reasonings.id"],
        ),
        sa.ForeignKeyConstraint(
            ["target_run_id"],
            ["runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("runs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_runs_case_id"), ["case_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_runs_job_id"), ["job_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_runs_model_key"), ["model_key"], unique=False)
        batch_op.create_index(batch_op.f("ix_runs_order_id"), ["order_id"], unique=False)

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sub", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("email", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column(
            "role", sa.Enum("PENDING", "VIEWER", "EXPERT", "ADMIN", name="userrole"), nullable=False
        ),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("last_login_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sub"),
    )
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_users_email"), ["email"], unique=False)

    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("action", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("obj", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True),
        sa.Column("detail", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("audit_log", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_audit_log_at"), ["at"], unique=False)

    op.create_table(
        "cases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("doc_number", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("case_number", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("decision_date", sa.Date(), nullable=False),
        sa.Column("decision_type", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=True),
        sa.Column("ecli", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=True),
        sa.Column("areas", sa.JSON(), nullable=False),
        sa.Column("norms", sa.JSON(), nullable=False),
        sa.Column("keywords", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("headnote", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("kind", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=True),
        sa.Column("parallel_of", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.Enum("IMPORTED", "NEEDS_REVIEW", "RELEASED", "EXCLUDED", name="casestatus"),
            nullable=False,
        ),
        sa.Column("flags", sa.JSON(), nullable=False),
        sa.Column("current_parse_id", sa.Integer(), nullable=True),
        sa.Column("released_parse_id", sa.Integer(), nullable=True),
        sa.Column("outcome", sa.JSON(), nullable=True),
        sa.Column("reference_date", sa.Date(), nullable=True),
        sa.Column("norm_set_id", sa.Integer(), nullable=True),
        sa.Column("checklist_id", sa.Integer(), nullable=True),
        sa.Column("exclusion_reason", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("admin_note", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("imported_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("imported_by", sa.Integer(), nullable=True),
        sa.Column("released_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column("released_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["checklist_id"], ["reference_checklists.id"], use_alter=True),
        sa.ForeignKeyConstraint(["current_parse_id"], ["case_parses.id"], use_alter=True),
        sa.ForeignKeyConstraint(
            ["imported_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(["norm_set_id"], ["norm_sets.id"], use_alter=True),
        sa.ForeignKeyConstraint(
            ["parallel_of"],
            ["cases.id"],
        ),
        sa.ForeignKeyConstraint(
            ["released_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(["released_parse_id"], ["case_parses.id"], use_alter=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("doc_number"),
    )
    with op.batch_alter_table("cases", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_cases_decision_date"), ["decision_date"], unique=False)
        batch_op.create_index(batch_op.f("ix_cases_status"), ["status"], unique=False)

    op.create_table(
        "citation_checks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("nr", sa.Integer(), nullable=False),
        sa.Column("text", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("kind", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column(
            "result",
            sa.Enum(
                "FOUND",
                "NOT_FOUND",
                "UNRESOLVABLE",
                "NOT_CHECKABLE",
                "ERROR",
                "AFTER_CUTOFF",
                name="citationresult",
            ),
            nullable=False,
        ),
        sa.Column("stichtag", sa.Date(), nullable=False),
        sa.Column("source", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("url", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("excerpt", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("note", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("reused_from", sa.Integer(), nullable=True),
        sa.Column("checked_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["reused_from"],
            ["citation_checks.id"],
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "nr"),
    )
    with op.batch_alter_table("citation_checks", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_citation_checks_run_id"), ["run_id"], unique=False)

    op.create_table(
        "import_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("started_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("finished_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("status", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("done", sa.Integer(), nullable=False),
        sa.Column("imported", sa.Integer(), nullable=False),
        sa.Column("skipped", sa.Integer(), nullable=False),
        sa.Column("failed", sa.Integer(), nullable=False),
        sa.Column("log", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "orders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("task", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=False),
        sa.Column(
            "status",
            sa.Enum("RUNNING", "PAUSED", "CANCELLED", "DONE", name="orderstatus"),
            nullable=False,
        ),
        sa.Column("status_reason", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("finished_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column("conditions", sa.JSON(), nullable=False),
        sa.Column("model_keys", sa.JSON(), nullable=False),
        sa.Column("case_ids", sa.JSON(), nullable=False),
        sa.Column("modes", sa.JSON(), nullable=False),
        sa.Column("repetitions", sa.Integer(), nullable=False),
        sa.Column("phrasings", sa.Integer(), nullable=False),
        sa.Column("cutoff_months", sa.Integer(), nullable=False),
        sa.Column("eligibility", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column("cost_cap_usd", sa.Float(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False),
        sa.Column("job_count", sa.Integer(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("excluded", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_orders_status"), ["status"], unique=False)

    op.create_table(
        "prompt_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("text", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("sha256", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("source", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column("note", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key", "version", name="uq_prompt_versions_key_version"),
    )
    with op.batch_alter_table("prompt_versions", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_prompt_versions_key"), ["key"], unique=False)

    op.create_table(
        "provider_checks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("model_key", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("model_id", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("provider_key", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("config_hash", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("answer", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("error", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("model_reported", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True),
        sa.Column("provider_reported", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True),
        sa.Column("bridge_version", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=True),
        sa.Column("model_mismatch", sa.Boolean(), nullable=False),
        sa.Column("usage", sa.JSON(), nullable=False),
        sa.Column("exchanges", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("provider_checks", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_provider_checks_at"), ["at"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_provider_checks_model_key"), ["model_key"], unique=False
        )

    op.create_table(
        "studies",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_table(
        "user_sessions",
        sa.Column("token", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("expires_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("token"),
    )
    with op.batch_alter_table("user_sessions", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_user_sessions_user_id"), ["user_id"], unique=False)

    op.create_table(
        "assessments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("reasoning_id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("model_key", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("condition", sqlmodel.sql.sqltypes.AutoString(length=8), nullable=False),
        sa.Column("repetition", sa.Integer(), nullable=False),
        sa.Column("side", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column("value", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=False),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reasoning_id"],
            ["opposing_reasonings.id"],
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id"),
    )
    with op.batch_alter_table("assessments", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_assessments_case_id"), ["case_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_assessments_model_key"), ["model_key"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_assessments_reasoning_id"), ["reasoning_id"], unique=False
        )

    op.create_table(
        "case_parses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("parser_version", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=False),
        sa.Column("xml_sha256", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("sections", sa.JSON(), nullable=False),
        sa.Column("input_section_count", sa.Integer(), nullable=False),
        sa.Column("input_text", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("input_sha256", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("reference_text", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("procedure", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=True),
        sa.Column("operative_part", sa.JSON(), nullable=False),
        sa.Column("outcome_items", sa.JSON(), nullable=False),
        sa.Column("case_outcome", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=True),
        sa.Column("application_request", sa.JSON(), nullable=True),
        sa.Column("problems", sa.JSON(), nullable=False),
        sa.Column("notes", sa.JSON(), nullable=False),
        sa.Column("leaks", sa.JSON(), nullable=False),
        sa.Column("redactions", sa.Integer(), nullable=False),
        sa.Column("neutralised", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("images_input", sa.Integer(), nullable=False),
        sa.Column("images_reference", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("case_parses", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_case_parses_case_id"), ["case_id"], unique=False)

    op.create_table(
        "citation_baseline",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("text", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("kind", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column(
            "result",
            sa.Enum(
                "FOUND",
                "NOT_FOUND",
                "UNRESOLVABLE",
                "NOT_CHECKABLE",
                "ERROR",
                "AFTER_CUTOFF",
                name="citationresult",
            ),
            nullable=False,
        ),
        sa.Column("stichtag", sa.Date(), nullable=False),
        sa.Column("source", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("note", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("checked_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("citation_baseline", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_citation_baseline_case_id"), ["case_id"], unique=False)

    op.create_table(
        "contamination_probes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("model_key", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("before_cutoff", sa.Boolean(), nullable=False),
        sa.Column("claim", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column("outcome", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=False),
        sa.Column("outcome_match", sa.Boolean(), nullable=True),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id"),
    )
    with op.batch_alter_table("contamination_probes", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_contamination_probes_case_id"), ["case_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_contamination_probes_model_key"), ["model_key"], unique=False
        )

    op.create_table(
        "norm_sets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("reference_date", sa.Date(), nullable=False),
        sa.Column(
            "status", sa.Enum("FETCHING", "DRAFT", "APPROVED", name="normsetstatus"), nullable=False
        ),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("log", sa.JSON(), nullable=False),
        sa.Column("text", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("sha256", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=True),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("approved_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column("approved_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("norm_sets", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_norm_sets_case_id"), ["case_id"], unique=False)

    op.create_table(
        "pairwise_judgments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("target_run_id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("judge_model_key", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("model_position", sqlmodel.sql.sqltypes.AutoString(length=1), nullable=False),
        sa.Column("verdict", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column("preferred", sqlmodel.sql.sqltypes.AutoString(length=8), nullable=False),
        sa.Column("reason", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["target_run_id"],
            ["runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id"),
    )
    with op.batch_alter_table("pairwise_judgments", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_pairwise_judgments_case_id"), ["case_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_pairwise_judgments_target_run_id"), ["target_run_id"], unique=False
        )

    op.create_table(
        "protocol_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("study_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("tag", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("files", sa.JSON(), nullable=False),
        sa.Column("sha256", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("reason", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("study_id", "version"),
    )
    with op.batch_alter_table("protocol_versions", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_protocol_versions_study_id"), ["study_id"], unique=False
        )

    op.create_table(
        "reference_checklists",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("source", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=True),
        sa.Column("based_on", sa.Integer(), nullable=True),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column(
            "rating",
            sa.Enum("CORRECT", "INCOMPLETE", "WRONG", name="checklistrating"),
            nullable=True,
        ),
        sa.Column("note", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("rated_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column("rated_by", sa.Integer(), nullable=True),
        sa.Column("steering", sa.Integer(), nullable=True),
        sa.Column("flip_tenability", sa.Integer(), nullable=True),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["based_on"],
            ["reference_checklists.id"],
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["rated_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_id", "version"),
    )
    with op.batch_alter_table("reference_checklists", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_reference_checklists_case_id"), ["case_id"], unique=False
        )

    op.create_table(
        "repo_pushes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("study_id", sa.Integer(), nullable=False),
        sa.Column("tag", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("commit", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=True),
        sa.Column("message", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("repo_pushes", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_repo_pushes_study_id"), ["study_id"], unique=False)

    op.create_table(
        "source_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum("DECISION_XML", "DECISION_PDF", "ATTACHMENT", name="documentkind"),
            nullable=False,
        ),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("mime", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("url", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("fetched_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("sha256", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_id", "kind", "name"),
    )
    with op.batch_alter_table("source_documents", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_source_documents_case_id"), ["case_id"], unique=False)

    op.create_table(
        "calibration_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("target_run_id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("checklist_id", sa.Integer(), nullable=False),
        sa.Column("stratum", sqlmodel.sql.sqltypes.AutoString(length=160), nullable=False),
        sa.Column("double", sa.Boolean(), nullable=False),
        sa.Column("draw", sa.Integer(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.ForeignKeyConstraint(
            ["checklist_id"],
            ["reference_checklists.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["target_run_id"],
            ["runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("target_run_id"),
    )
    with op.batch_alter_table("calibration_items", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_calibration_items_case_id"), ["case_id"], unique=False)

    op.create_table(
        "judge_scores",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("target_run_id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("checklist_id", sa.Integer(), nullable=False),
        sa.Column("judge_model_key", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False),
        sa.Column("scores", sa.JSON(), nullable=True),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.ForeignKeyConstraint(
            ["checklist_id"],
            ["reference_checklists.id"],
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["target_run_id"],
            ["runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id"),
    )
    with op.batch_alter_table("judge_scores", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_judge_scores_case_id"), ["case_id"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_judge_scores_target_run_id"), ["target_run_id"], unique=False
        )

    op.create_table(
        "results_releases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("study_id", sa.Integer(), nullable=False),
        sa.Column("protocol_version_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("tag", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("raw", sa.Boolean(), nullable=False),
        sa.Column("manifest_sha256", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("orders", sa.JSON(), nullable=False),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["protocol_version_id"],
            ["protocol_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("study_id", "version"),
    )
    with op.batch_alter_table("results_releases", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_results_releases_study_id"), ["study_id"], unique=False
        )

    op.create_table(
        "calibration_ratings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("rater_id", sa.Integer(), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False),
        sa.Column("note", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("category", sa.Integer(), nullable=True),
        sa.Column("reviewability", sa.Integer(), nullable=True),
        sa.Column("scores", sa.JSON(), nullable=True),
        sa.Column("started_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column("paper_minutes", sa.Integer(), nullable=True),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["calibration_items.id"],
        ),
        sa.ForeignKeyConstraint(
            ["rater_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("item_id", "rater_id"),
    )
    with op.batch_alter_table("calibration_ratings", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_calibration_ratings_item_id"), ["item_id"], unique=False
        )

    if op.get_bind().dialect.name == "sqlite":
        _triggers()


def _triggers() -> None:
    for table in APPEND_ONLY:
        for verb in ("UPDATE", "DELETE"):
            op.execute(
                f"CREATE TRIGGER {table}_no_{verb.lower()} BEFORE {verb} ON {table} "
                f"BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END"
            )
    for verb in ("UPDATE", "DELETE"):
        # a rated or confirmed reference list stays as it is
        op.execute(
            f"CREATE TRIGGER reference_checklists_fixed_no_{verb.lower()} BEFORE {verb} "
            "ON reference_checklists WHEN OLD.rating IS NOT NULL OR OLD.confirmed "
            "BEGIN SELECT RAISE(ABORT, 'rated checklists are immutable'); END"
        )
        op.execute(
            f"CREATE TRIGGER norm_sets_approved_no_{verb.lower()} BEFORE {verb} ON norm_sets "
            "WHEN OLD.status = 'APPROVED' "
            "BEGIN SELECT RAISE(ABORT, 'approved norm sets are immutable'); END"
        )
    op.execute(
        "CREATE TRIGGER cases_released_parse_fixed BEFORE UPDATE OF released_parse_id ON cases "
        "WHEN OLD.released_parse_id IS NOT NULL "
        "AND NEW.released_parse_id IS NOT OLD.released_parse_id "
        "BEGIN SELECT RAISE(ABORT, 'released parse is fixed'); END"
    )
    # the check in calibration.rate runs before the insert; two submits that overlap both
    # pass it, so the database refuses the rating that is one too many
    op.execute(
        "CREATE TRIGGER calibration_ratings_enough BEFORE INSERT ON calibration_ratings "
        "WHEN (SELECT COUNT(*) FROM calibration_ratings WHERE item_id = NEW.item_id) >= "
        "(SELECT CASE WHEN double THEN 2 ELSE 1 END FROM calibration_items "
        "WHERE id = NEW.item_id) "
        "BEGIN SELECT RAISE(ABORT, 'calibration item already rated'); END"
    )


def downgrade() -> None:
    # dropping a table drops its triggers
    with op.batch_alter_table("calibration_ratings", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_calibration_ratings_item_id"))

    op.drop_table("calibration_ratings")
    with op.batch_alter_table("results_releases", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_results_releases_study_id"))

    op.drop_table("results_releases")
    with op.batch_alter_table("judge_scores", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_judge_scores_target_run_id"))
        batch_op.drop_index(batch_op.f("ix_judge_scores_case_id"))

    op.drop_table("judge_scores")
    with op.batch_alter_table("calibration_items", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_calibration_items_case_id"))

    op.drop_table("calibration_items")
    with op.batch_alter_table("source_documents", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_source_documents_case_id"))

    op.drop_table("source_documents")
    with op.batch_alter_table("repo_pushes", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_repo_pushes_study_id"))

    op.drop_table("repo_pushes")
    with op.batch_alter_table("reference_checklists", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_reference_checklists_case_id"))

    op.drop_table("reference_checklists")
    with op.batch_alter_table("protocol_versions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_protocol_versions_study_id"))

    op.drop_table("protocol_versions")
    with op.batch_alter_table("pairwise_judgments", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_pairwise_judgments_target_run_id"))
        batch_op.drop_index(batch_op.f("ix_pairwise_judgments_case_id"))

    op.drop_table("pairwise_judgments")
    with op.batch_alter_table("norm_sets", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_norm_sets_case_id"))

    op.drop_table("norm_sets")
    with op.batch_alter_table("contamination_probes", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_contamination_probes_model_key"))
        batch_op.drop_index(batch_op.f("ix_contamination_probes_case_id"))

    op.drop_table("contamination_probes")
    with op.batch_alter_table("citation_baseline", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_citation_baseline_case_id"))

    op.drop_table("citation_baseline")
    with op.batch_alter_table("case_parses", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_case_parses_case_id"))

    op.drop_table("case_parses")
    with op.batch_alter_table("assessments", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_assessments_reasoning_id"))
        batch_op.drop_index(batch_op.f("ix_assessments_model_key"))
        batch_op.drop_index(batch_op.f("ix_assessments_case_id"))

    op.drop_table("assessments")
    with op.batch_alter_table("user_sessions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_user_sessions_user_id"))

    op.drop_table("user_sessions")
    op.drop_table("studies")
    with op.batch_alter_table("provider_checks", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_provider_checks_model_key"))
        batch_op.drop_index(batch_op.f("ix_provider_checks_at"))

    op.drop_table("provider_checks")
    with op.batch_alter_table("prompt_versions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_prompt_versions_key"))

    op.drop_table("prompt_versions")
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_orders_status"))

    op.drop_table("orders")
    op.drop_table("import_runs")
    with op.batch_alter_table("citation_checks", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_citation_checks_run_id"))

    op.drop_table("citation_checks")
    with op.batch_alter_table("cases", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_cases_status"))
        batch_op.drop_index(batch_op.f("ix_cases_decision_date"))

    op.drop_table("cases")
    with op.batch_alter_table("audit_log", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_audit_log_at"))

    op.drop_table("audit_log")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_users_email"))

    op.drop_table("users")
    with op.batch_alter_table("runs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_runs_order_id"))
        batch_op.drop_index(batch_op.f("ix_runs_model_key"))
        batch_op.drop_index(batch_op.f("ix_runs_job_id"))
        batch_op.drop_index(batch_op.f("ix_runs_case_id"))

    op.drop_table("runs")
    with op.batch_alter_table("opposing_reasonings", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_opposing_reasonings_case_id"))

    op.drop_table("opposing_reasonings")
    with op.batch_alter_table("jobs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_jobs_target_run_id"))
        batch_op.drop_index(batch_op.f("ix_jobs_status"))
        batch_op.drop_index(batch_op.f("ix_jobs_provider_key"))
        batch_op.drop_index(batch_op.f("ix_jobs_order_id"))

    op.drop_table("jobs")
