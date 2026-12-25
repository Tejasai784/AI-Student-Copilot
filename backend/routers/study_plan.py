"""Adaptive study planner router."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from backend.deps import get_db_session, get_optional_current_user
from backend.schemas import (
    ApiResponse,
    PlanGenerateRequest,
    ReminderResponse,
    ReminderUpdateRequest,
    StudyPlanResponse,
    StudySessionResponse,
    StudySessionUpdateRequest,
    StudyTaskResponse,
)
from database.models import User, StudyPlan, StudyTask
from database.academic_crud import get_active_study_plan, complete_study_task
from database.agent_crud import (
    list_study_sessions,
    list_user_reminders,
    update_reminder_status,
)
from services.planner_service import generate_study_plan
from services.scheduling_service import calculate_remaining_study_hours
from tools.registry import get_tool_registry

router = APIRouter(prefix="/api/v1/study-plan", tags=["Study Planner"])


def _can_access_plan(plan: Optional[StudyPlan], user_id: int) -> bool:
    if not plan:
        return False
    return plan.user_id == user_id or (plan.user_id is None and user_id == 1)


@router.get("", response_model=ApiResponse[Optional[StudyPlanResponse]])
def get_current_plan(
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Retrieves the active study plan and its scheduled tasks."""
    user_id = user.id if user else 1
    plan = get_active_study_plan(db, user_id=user_id)
    if not plan:
        return ApiResponse(success=True, data=None, message="No active study plan found.")

    tasks = [StudyTaskResponse.model_validate(t) for t in sorted(plan.tasks, key=lambda x: (x.scheduled_date, x.priority))]
    plan_dict = {
        "id": plan.id,
        "title": plan.title,
        "horizon": plan.horizon,
        "status": plan.status,
        "exam_focus": plan.exam_focus,
        "notes": plan.notes,
        "tasks": tasks,
        "created_at": plan.created_at
    }
    return ApiResponse(success=True, data=StudyPlanResponse(**plan_dict))


@router.post("/generate", response_model=ApiResponse[StudyPlanResponse])
def generate_new_plan(
    req: PlanGenerateRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Generates an adaptive daily or weekly study schedule based on weak topics and syllabus."""
    user_id = user.id if user else 1
    plan = generate_study_plan(
        db=db,
        horizon=req.horizon,
        exam_focus=req.exam_focus,
        session_minutes=req.daily_minutes,
        user_id=user_id,
    )
    db.commit()

    tasks = [StudyTaskResponse.model_validate(t) for t in sorted(plan.tasks, key=lambda x: (x.scheduled_date, x.priority))]
    plan_dict = {
        "id": plan.id,
        "title": plan.title,
        "horizon": plan.horizon,
        "status": plan.status,
        "exam_focus": plan.exam_focus,
        "notes": plan.notes,
        "tasks": tasks,
        "created_at": plan.created_at
    }
    return ApiResponse(
        success=True,
        data=StudyPlanResponse(**plan_dict),
        message="New adaptive study plan generated successfully."
    )


@router.patch("/tasks/{task_id}/toggle", response_model=ApiResponse[StudyTaskResponse])
def toggle_task(
    task_id: int,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Toggles completion status for a study task owned by the authenticated student."""
    user_id = user.id if user else 1
    task = db.query(StudyTask).filter(StudyTask.id == task_id).first()
    if not task or not _can_access_plan(task.plan, user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study task not found.")

    updated_task = complete_study_task(db, task_id, completed=(task.status != "COMPLETED"))
    db.commit()
    return ApiResponse(
        success=True,
        data=StudyTaskResponse.model_validate(updated_task),
        message=f"Task marked as {updated_task.status}."
    )


@router.get("/sessions", response_model=ApiResponse[Dict[str, Any]])
def list_planner_sessions(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    subject_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Lists persisted conflict-checked StudySessions and verified hours summary."""
    user_id = user.id if user else 1
    rows = list_study_sessions(
        db,
        user_id=user_id,
        start_date=start_date,
        end_date=end_date,
        subject_id=subject_id,
        status=status_filter,
    )
    summary = calculate_remaining_study_hours(db, user_id=user_id, subject_id=subject_id)
    return ApiResponse(
        success=True,
        data={
            "sessions": [StudySessionResponse.model_validate(r).model_dump() for r in rows],
            "hours_summary": summary,
        },
    )


@router.patch("/sessions/{session_id}", response_model=ApiResponse[Dict[str, Any]])
def update_planner_session(
    session_id: int,
    req: StudySessionUpdateRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Marks a StudySession completed/missed or updates its time slot cleanly."""
    user_id = user.id if user else 1
    reg = get_tool_registry()
    if req.status and req.status.strip().upper() == "COMPLETED" and not req.session_date and not req.start_time:
        out = reg.execute_tool(
            "mark_study_session_completed",
            {"session_id": session_id, "notes": req.notes},
            db=db,
            user_id=user_id,
            approved=True,
        )
    else:
        args: Dict[str, Any] = {"session_id": session_id}
        if req.status is not None:
            args["status"] = req.status
        if req.session_date is not None:
            args["session_date"] = req.session_date.isoformat()
        if req.start_time is not None:
            args["start_time"] = req.start_time
        if req.end_time is not None:
            args["end_time"] = req.end_time
        if req.duration_minutes is not None:
            args["duration_minutes"] = req.duration_minutes
        if req.notes is not None:
            args["notes"] = req.notes
        out = reg.execute_tool("update_study_session", args, db=db, user_id=user_id, approved=True)

    if not out.get("ok"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND if out.get("error_code") == "NOT_FOUND" else status.HTTP_400_BAD_REQUEST,
            detail=out.get("error") or "Unable to update session.",
        )
    db.commit()
    return ApiResponse(success=True, data=out)


@router.get("/reminders", response_model=ApiResponse[List[ReminderResponse]])
def list_planner_reminders(
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Lists in-app persisted reminders for the authenticated student."""
    user_id = user.id if user else 1
    rows = list_user_reminders(db, user_id=user_id, status=status_filter, limit=100)
    return ApiResponse(success=True, data=[ReminderResponse.model_validate(r) for r in rows])


@router.patch("/reminders/{reminder_id}", response_model=ApiResponse[ReminderResponse])
def update_planner_reminder(
    reminder_id: int,
    req: ReminderUpdateRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Updates reminder status (e.g., DISMISSED or ACKNOWLEDGED)."""
    user_id = user.id if user else 1
    row = update_reminder_status(db, reminder_id=reminder_id, user_id=user_id, status=req.status)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found.")
    db.commit()
    return ApiResponse(success=True, data=ReminderResponse.model_validate(row))


@router.get("/reminders/export.ics")
def export_reminders_ics(
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Exports planned StudySessions and Reminders as an RFC 5545 .ics calendar file."""
    user_id = user.id if user else 1
    sessions = list_study_sessions(db, user_id=user_id, status="PLANNED")
    reminders = list_user_reminders(db, user_id=user_id, status="PENDING", limit=100)

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//AI Student Copilot//Autonomous Study Agent 3.0//EN",
        "CALSCALE:GREGORIAN",
    ]
    for s in sessions:
        d_str = s.session_date.strftime("%Y%m%d")
        st_str = s.start_time.replace(":", "") + "00"
        en_str = s.end_time.replace(":", "") + "00"
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:asip-session-{s.id}@copilot.local",
            f"DTSTART:{d_str}T{st_str}",
            f"DTEND:{d_str}T{en_str}",
            f"SUMMARY:{s.topic_name}",
            "BEGIN:VALARM",
            "TRIGGER:-PT15M",
            "ACTION:DISPLAY",
            f"DESCRIPTION:Study session starting: {s.topic_name}",
            "END:VALARM",
            "END:VEVENT",
        ])
    for r in reminders:
        if r.study_session_id:
            continue
        dt_str = r.remind_at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:asip-reminder-{r.id}@copilot.local",
            f"DTSTART:{dt_str}",
            f"SUMMARY:{r.title}",
            "END:VEVENT",
        ])
    lines.append("END:VCALENDAR")
    ics_body = "\r\n".join(lines) + "\r\n"
    return Response(
        content=ics_body,
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="study-plan.ics"'},
    )
