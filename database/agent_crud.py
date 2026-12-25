"""CRUD & lifecycle state persistence for Autonomous AI Study Agent 3.0."""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from database.models import (
    ActionApproval,
    AgentRun,
    Reminder,
    StudySession,
    utc_now,
)

AGENT_LIFECYCLE_STATES = (
    "RECEIVED",
    "CLASSIFYING",
    "CONTEXT_LOADING",
    "PLANNING",
    "VALIDATING",
    "AWAITING_APPROVAL",
    "TOOL_EXECUTION",
    "VERIFYING",
    "SYNTHESIZING",
    "COMPLETED",
    "FAILED",
    "PARTIALLY_COMPLETED",
    "CANCELLED",
    "WAITING_FOR_INPUT",
)


def _scope_user(query, column, user_id: Optional[int]):
    if user_id is None:
        return query
    if user_id == 1:
        return query.filter(or_(column == 1, column.is_(None)))
    return query.filter(column == user_id)


def _safe_loads(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


# ============================================================================
# AgentRun Lifecycle Management
# ============================================================================

def record_agent_state(
    db: Session,
    run: AgentRun,
    new_state: str,
    note: str = "",
    extra: Optional[Dict[str, Any]] = None,
) -> AgentRun:
    """Appends an immutable state transition entry onto AgentRun.state_history_json."""
    state_up = (new_state or "RECEIVED").strip().upper()
    if state_up not in AGENT_LIFECYCLE_STATES:
        state_up = "FAILED"
    history = _safe_loads(run.state_history_json, [])
    history.append({
        "state": state_up,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "note": note[:300],
        **(extra or {}),
    })
    run.lifecycle_state = state_up
    run.state_history_json = json.dumps(history, ensure_ascii=False)
    if state_up == "AWAITING_APPROVAL":
        run.status = "AWAITING_APPROVAL"
    elif state_up == "COMPLETED":
        run.status = "SUCCESS"
        run.finished_at = run.finished_at or utc_now()
    elif state_up in {"FAILED", "PARTIALLY_COMPLETED", "CANCELLED"}:
        run.status = state_up
        run.finished_at = run.finished_at or utc_now()
    db.flush()
    return run


def get_user_agent_runs(db: Session, user_id: Optional[int], limit: int = 20) -> List[AgentRun]:
    q = _scope_user(db.query(AgentRun), AgentRun.user_id, user_id)
    return q.order_by(AgentRun.started_at.desc()).limit(limit).all()


def get_user_agent_run(db: Session, run_id: int, user_id: Optional[int]) -> Optional[AgentRun]:
    q = _scope_user(db.query(AgentRun).filter(AgentRun.id == run_id), AgentRun.user_id, user_id)
    return q.first()


# ============================================================================
# StudySession CRUD (Conflict-Checked Study Timetable Blocks)
# ============================================================================

def create_study_sessions_batch(
    db: Session,
    *,
    user_id: int,
    sessions_data: List[Dict[str, Any]],
    plan_id: Optional[int] = None,
    goal_id: Optional[int] = None,
    archive_previous_for_subject: Optional[int] = None,
) -> List[StudySession]:
    if archive_previous_for_subject is not None:
        prev_q = _scope_user(db.query(StudySession), StudySession.user_id, user_id).filter(
            StudySession.subject_id == archive_previous_for_subject,
            StudySession.status == "PLANNED",
        )
        for s in prev_q.all():
            s.status = "RESCHEDULED"

    created: List[StudySession] = []
    for item in sessions_data:
        sess_date = item["session_date"]
        if isinstance(sess_date, str):
            sess_date = date.fromisoformat(sess_date[:10])
        row = StudySession(
            user_id=user_id,
            plan_id=plan_id,
            goal_id=goal_id,
            subject_id=item.get("subject_id"),
            topic_name=str(item.get("topic_name") or "Study Session")[:255],
            unit_number=item.get("unit_number"),
            session_date=sess_date,
            start_time=str(item["start_time"])[:10],
            end_time=str(item["end_time"])[:10],
            duration_minutes=int(item["duration_minutes"]),
            status=str(item.get("status") or "PLANNED")[:25],
            source=str(item.get("source") or "agent")[:25],
            notes=item.get("notes"),
        )
        db.add(row)
        created.append(row)
    db.flush()
    return created


def list_study_sessions(
    db: Session,
    *,
    user_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    subject_id: Optional[int] = None,
    status: Optional[str] = None,
    plan_id: Optional[int] = None,
) -> List[StudySession]:
    q = _scope_user(db.query(StudySession), StudySession.user_id, user_id)
    if start_date is not None:
        q = q.filter(StudySession.session_date >= start_date)
    if end_date is not None:
        q = q.filter(StudySession.session_date <= end_date)
    if subject_id is not None:
        q = q.filter(StudySession.subject_id == subject_id)
    if status is not None:
        q = q.filter(StudySession.status == status.upper())
    if plan_id is not None:
        q = q.filter(StudySession.plan_id == plan_id)
    return q.order_by(StudySession.session_date.asc(), StudySession.start_time.asc(), StudySession.id.asc()).all()


def get_study_session_for_user(db: Session, session_id: int, user_id: int) -> Optional[StudySession]:
    q = _scope_user(
        db.query(StudySession).filter(StudySession.id == session_id),
        StudySession.user_id,
        user_id,
    )
    return q.first()


def update_study_session_record(
    db: Session,
    session_id: int,
    user_id: int,
    *,
    status: Optional[str] = None,
    session_date: Optional[date] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    duration_minutes: Optional[int] = None,
    notes: Optional[str] = None,
) -> Optional[StudySession]:
    row = get_study_session_for_user(db, session_id, user_id)
    if not row:
        return None
    if status is not None:
        row.status = status.strip().upper()
        if row.status == "COMPLETED":
            row.completed_at = utc_now()
        elif row.status == "PLANNED":
            row.completed_at = None
    if session_date is not None:
        row.session_date = session_date
    if start_time is not None:
        row.start_time = start_time[:10]
    if end_time is not None:
        row.end_time = end_time[:10]
    if duration_minutes is not None:
        row.duration_minutes = int(duration_minutes)
    if notes is not None:
        row.notes = notes
    db.flush()
    return row


# ============================================================================
# Reminder CRUD
# ============================================================================

def create_reminders_batch(
    db: Session,
    *,
    user_id: int,
    reminders_data: List[Dict[str, Any]],
) -> List[Reminder]:
    created: List[Reminder] = []
    for item in reminders_data:
        remind_at = item["remind_at"]
        if isinstance(remind_at, str):
            remind_at = datetime.fromisoformat(remind_at.replace("Z", "+00:00"))
        row = Reminder(
            user_id=user_id,
            study_session_id=item.get("study_session_id"),
            study_task_id=item.get("study_task_id"),
            calendar_event_id=item.get("calendar_event_id"),
            title=str(item["title"])[:255],
            remind_at=remind_at,
            channel=str(item.get("channel") or "in_app")[:30],
            status=str(item.get("status") or "PENDING")[:25],
        )
        db.add(row)
        created.append(row)
    db.flush()
    return created


def list_user_reminders(
    db: Session,
    *,
    user_id: int,
    status: Optional[str] = None,
    limit: int = 50,
) -> List[Reminder]:
    q = _scope_user(db.query(Reminder), Reminder.user_id, user_id)
    if status:
        q = q.filter(Reminder.status == status.upper())
    return q.order_by(Reminder.remind_at.asc(), Reminder.id.asc()).limit(limit).all()


def update_reminder_status(
    db: Session,
    reminder_id: int,
    user_id: int,
    status: str,
) -> Optional[Reminder]:
    row = _scope_user(
        db.query(Reminder).filter(Reminder.id == reminder_id),
        Reminder.user_id,
        user_id,
    ).first()
    if not row:
        return None
    row.status = status.strip().upper()
    db.flush()
    return row


# ============================================================================
# ActionApproval CRUD (Idempotent Hybrid Approval Gate)
# ============================================================================

def create_action_approval(
    db: Session,
    *,
    user_id: int,
    agent_run_id: Optional[int],
    conversation_id: Optional[int],
    summary: str,
    affected_utilities: List[str],
    proposed_actions: List[Dict[str, Any]],
    preview: Dict[str, Any],
    idempotency_key: Optional[str] = None,
) -> ActionApproval:
    key = idempotency_key or f"appr_{uuid.uuid4().hex}"
    existing = _scope_user(
        db.query(ActionApproval).filter(ActionApproval.idempotency_key == key),
        ActionApproval.user_id,
        user_id,
    ).first()
    if existing:
        return existing

    row = ActionApproval(
        approval_key=uuid.uuid4().hex[:16],
        agent_run_id=agent_run_id,
        user_id=user_id,
        conversation_id=conversation_id,
        summary=summary,
        affected_utilities_json=json.dumps(affected_utilities, ensure_ascii=False),
        proposed_actions_json=json.dumps(proposed_actions, ensure_ascii=False, default=str),
        preview_json=json.dumps(preview, ensure_ascii=False, default=str),
        status="PENDING",
        idempotency_key=key,
    )
    db.add(row)
    db.flush()
    return row


def get_approval_for_user(db: Session, approval_id: int, user_id: int) -> Optional[ActionApproval]:
    return _scope_user(
        db.query(ActionApproval).filter(ActionApproval.id == approval_id),
        ActionApproval.user_id,
        user_id,
    ).first()


def list_user_approvals(db: Session, user_id: int, status: Optional[str] = None, limit: int = 20) -> List[ActionApproval]:
    q = _scope_user(db.query(ActionApproval), ActionApproval.user_id, user_id)
    if status:
        q = q.filter(ActionApproval.status == status.upper())
    return q.order_by(ActionApproval.created_at.desc()).limit(limit).all()
