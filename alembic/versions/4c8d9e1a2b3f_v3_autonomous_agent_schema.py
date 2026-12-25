"""v3_autonomous_agent_schema

Revision ID: 4c8d9e1a2b3f
Revises: 26e44e24ed76
Create Date: 2026-12-25 11:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4c8d9e1a2b3f"
down_revision: Union[str, Sequence[str], None] = "26e44e24ed76"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Additive, idempotent schema upgrade for Autonomous AI Study Agent 3.0."""
    bind = op.get_bind()
    insp = sa.inspect(bind)

    def _cols(table: str) -> set[str]:
        return {c["name"] for c in insp.get_columns(table)} if insp.has_table(table) else set()

    if insp.has_table("student_settings"):
        existing = _cols("student_settings")
        with op.batch_alter_table("student_settings", schema=None) as batch_op:
            if "timezone" not in existing:
                batch_op.add_column(sa.Column("timezone", sa.String(length=60), server_default="Asia/Kolkata", nullable=False))
            if "daily_max_study_hours" not in existing:
                batch_op.add_column(sa.Column("daily_max_study_hours", sa.Float(), server_default="6.0", nullable=False))
            if "preferred_study_windows_json" not in existing:
                batch_op.add_column(sa.Column("preferred_study_windows_json", sa.Text(), nullable=True))
            if "auto_approve_routine_writes" not in existing:
                batch_op.add_column(sa.Column("auto_approve_routine_writes", sa.Boolean(), server_default=sa.text("false"), nullable=False))

    if insp.has_table("agent_runs"):
        existing = _cols("agent_runs")
        with op.batch_alter_table("agent_runs", schema=None) as batch_op:
            if "user_id" not in existing:
                batch_op.add_column(sa.Column("user_id", sa.Integer(), nullable=True))
                batch_op.create_index(batch_op.f("ix_agent_runs_user_id"), ["user_id"], unique=False)
            if "conversation_id" not in existing:
                batch_op.add_column(sa.Column("conversation_id", sa.Integer(), nullable=True))
                batch_op.create_index(batch_op.f("ix_agent_runs_conversation_id"), ["conversation_id"], unique=False)
            if "correlation_id" not in existing:
                batch_op.add_column(sa.Column("correlation_id", sa.String(length=64), nullable=True))
                batch_op.create_index(batch_op.f("ix_agent_runs_correlation_id"), ["correlation_id"], unique=False)
            if "lifecycle_state" not in existing:
                batch_op.add_column(sa.Column("lifecycle_state", sa.String(length=40), server_default="RECEIVED", nullable=False))
            if "state_history_json" not in existing:
                batch_op.add_column(sa.Column("state_history_json", sa.Text(), nullable=True))
            if "verification_json" not in existing:
                batch_op.add_column(sa.Column("verification_json", sa.Text(), nullable=True))

    if insp.has_table("tool_calls"):
        existing = _cols("tool_calls")
        with op.batch_alter_table("tool_calls", schema=None) as batch_op:
            if "tool_call_id" not in existing:
                batch_op.add_column(sa.Column("tool_call_id", sa.String(length=80), nullable=True))
                batch_op.create_index(batch_op.f("ix_tool_calls_tool_call_id"), ["tool_call_id"], unique=False)
            if "error_code" not in existing:
                batch_op.add_column(sa.Column("error_code", sa.String(length=60), nullable=True))
            if "idempotency_key" not in existing:
                batch_op.add_column(sa.Column("idempotency_key", sa.String(length=120), nullable=True))
                batch_op.create_index(batch_op.f("ix_tool_calls_idempotency_key"), ["idempotency_key"], unique=False)
            if "completed_at" not in existing:
                batch_op.add_column(sa.Column("completed_at", sa.DateTime(), nullable=True))

    if not insp.has_table("study_sessions"):
        op.create_table(
            "study_sessions",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("plan_id", sa.Integer(), nullable=True),
            sa.Column("goal_id", sa.Integer(), nullable=True),
            sa.Column("subject_id", sa.Integer(), nullable=True),
            sa.Column("topic_name", sa.String(length=255), nullable=False),
            sa.Column("unit_number", sa.Integer(), nullable=True),
            sa.Column("session_date", sa.Date(), nullable=False),
            sa.Column("start_time", sa.String(length=10), nullable=False),
            sa.Column("end_time", sa.String(length=10), nullable=False),
            sa.Column("duration_minutes", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=25), nullable=False),
            sa.Column("source", sa.String(length=25), nullable=False),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["goal_id"], ["goals.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["plan_id"], ["study_plans.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["subject_id"], ["subjects.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    if not insp.has_table("reminders"):
        op.create_table(
            "reminders",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("study_session_id", sa.Integer(), nullable=True),
            sa.Column("study_task_id", sa.Integer(), nullable=True),
            sa.Column("calendar_event_id", sa.Integer(), nullable=True),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("remind_at", sa.DateTime(), nullable=False),
            sa.Column("channel", sa.String(length=30), nullable=False),
            sa.Column("status", sa.String(length=25), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["calendar_event_id"], ["academic_calendar_events.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["study_session_id"], ["study_sessions.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["study_task_id"], ["study_tasks.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    if not insp.has_table("action_approvals"):
        op.create_table(
            "action_approvals",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("approval_key", sa.String(length=80), nullable=False),
            sa.Column("agent_run_id", sa.Integer(), nullable=True),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("conversation_id", sa.Integer(), nullable=True),
            sa.Column("summary", sa.Text(), nullable=False),
            sa.Column("affected_utilities_json", sa.Text(), nullable=True),
            sa.Column("proposed_actions_json", sa.Text(), nullable=False),
            sa.Column("preview_json", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=30), nullable=False),
            sa.Column("execution_report_json", sa.Text(), nullable=True),
            sa.Column("idempotency_key", sa.String(length=120), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["agent_run_id"], ["agent_runs.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("approval_key"),
            sa.UniqueConstraint("idempotency_key"),
        )


def downgrade() -> None:
    op.drop_table("action_approvals")
    op.drop_table("reminders")
    op.drop_table("study_sessions")
    with op.batch_alter_table("tool_calls", schema=None) as batch_op:
        batch_op.drop_column("completed_at")
        batch_op.drop_column("idempotency_key")
        batch_op.drop_column("error_code")
        batch_op.drop_column("tool_call_id")
    with op.batch_alter_table("agent_runs", schema=None) as batch_op:
        batch_op.drop_column("verification_json")
        batch_op.drop_column("state_history_json")
        batch_op.drop_column("lifecycle_state")
        batch_op.drop_column("correlation_id")
        batch_op.drop_column("conversation_id")
        batch_op.drop_column("user_id")
    with op.batch_alter_table("student_settings", schema=None) as batch_op:
        batch_op.drop_column("auto_approve_routine_writes")
        batch_op.drop_column("preferred_study_windows_json")
        batch_op.drop_column("daily_max_study_hours")
        batch_op.drop_column("timezone")
