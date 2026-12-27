"""Student profile and dashboard router."""
from __future__ import annotations

from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel

from backend.deps import get_db_session, get_optional_current_user
from backend.schemas import ApiResponse, ProfileUpdateRequest, ProfileResponse
from database.models import User, StudentProfile, StudentSettings
from database.crud import (
    get_student_profile,
    create_or_update_student_profile,
    get_dashboard_summary
)
from database.academic_crud import get_student_settings, upsert_student_settings

router = APIRouter(prefix="/api/v1/students", tags=["Students"])


@router.get("/profile", response_model=ApiResponse[ProfileResponse])
def get_profile(
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Retrieves the student academic profile for the active student."""
    user_id = user.id if user else 1
    profile = get_student_profile(db, user_id=user_id)
    if not profile:
        default_name = (user.full_name or user.username) if user and user.id != 1 else "Alex Mercer"
        profile = create_or_update_student_profile(
            db=db,
            name=default_name,
            course="B.Tech Computer Science & Engineering",
            branch="Computer Science",
            year="3rd Year",
            semester="6th Semester",
            user_id=user_id,
        )
    return ApiResponse(success=True, data=ProfileResponse.model_validate(profile))


@router.put("/profile", response_model=ApiResponse[ProfileResponse])
def update_profile(
    req: ProfileUpdateRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Updates the active student's academic profile."""
    user_id = user.id if user else 1
    profile = create_or_update_student_profile(
        db=db,
        name=req.name,
        course=req.course,
        branch=req.branch,
        year=req.year,
        semester=req.semester,
        user_id=user_id,
    )
    return ApiResponse(success=True, data=ProfileResponse.model_validate(profile), message="Profile updated.")


@router.get("/settings", response_model=ApiResponse[Dict[str, Any]])
def get_settings_endpoint(
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Retrieves student learning, scheduling, and agent automation preferences."""
    user_id = user.id if user else 1
    stg = get_student_settings(db, user_id=user_id)
    if not stg:
        stg = upsert_student_settings(db, user_id=user_id)
    return ApiResponse(
        success=True,
        data={
            "preferred_provider": stg.preferred_provider,
            "default_answer_style": stg.default_answer_style,
            "default_difficulty": stg.default_difficulty,
            "preferred_session_minutes": stg.preferred_session_minutes,
            "weekly_study_hours": stg.weekly_study_hours,
            "theme": stg.theme,
            "timezone": getattr(stg, "timezone", "Asia/Kolkata") or "Asia/Kolkata",
            "daily_max_study_hours": float(getattr(stg, "daily_max_study_hours", 6.0) or 6.0),
            "preferred_study_windows_json": getattr(stg, "preferred_study_windows_json", None),
            "auto_approve_routine_writes": bool(getattr(stg, "auto_approve_routine_writes", False)),
        }
    )


class SettingsUpdateRequest(BaseModel):
    preferred_provider: Optional[str] = None
    default_answer_style: Optional[str] = None
    default_difficulty: Optional[str] = None
    preferred_session_minutes: Optional[int] = None
    weekly_study_hours: Optional[int] = None
    theme: Optional[str] = None
    timezone: Optional[str] = None
    daily_max_study_hours: Optional[float] = None
    preferred_study_windows_json: Optional[str] = None
    auto_approve_routine_writes: Optional[bool] = None


@router.put("/settings", response_model=ApiResponse[Dict[str, Any]])
def update_settings_endpoint(
    req: SettingsUpdateRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Updates student learning and scheduling preferences (preserves omitted fields)."""
    user_id = user.id if user else 1
    pref = None
    if req.preferred_provider is not None:
        cleaned_pref = req.preferred_provider.strip().lower()
        if cleaned_pref not in {"auto", "gemini", "grok", "openai"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="preferred_provider must be one of: auto, gemini, grok, openai.",
            )
        pref = cleaned_pref
    if req.daily_max_study_hours is not None and not (0.5 <= req.daily_max_study_hours <= 16.0):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="daily_max_study_hours must be between 0.5 and 16.0 hours.",
        )
    stg = upsert_student_settings(
        db=db,
        user_id=user_id,
        preferred_provider=pref,
        default_answer_style=req.default_answer_style,
        default_difficulty=req.default_difficulty,
        preferred_session_minutes=req.preferred_session_minutes,
        weekly_study_hours=req.weekly_study_hours,
        theme=req.theme,
    )
    if req.timezone is not None and req.timezone.strip():
        stg.timezone = req.timezone.strip()[:60]
    if req.daily_max_study_hours is not None:
        stg.daily_max_study_hours = float(req.daily_max_study_hours)
    if req.preferred_study_windows_json is not None:
        stg.preferred_study_windows_json = req.preferred_study_windows_json
    if req.auto_approve_routine_writes is not None:
        stg.auto_approve_routine_writes = bool(req.auto_approve_routine_writes)
    db.flush()
    return ApiResponse(
        success=True,
        data={
            "preferred_provider": stg.preferred_provider,
            "default_answer_style": stg.default_answer_style,
            "default_difficulty": stg.default_difficulty,
            "preferred_session_minutes": stg.preferred_session_minutes,
            "weekly_study_hours": stg.weekly_study_hours,
            "theme": stg.theme,
            "timezone": stg.timezone,
            "daily_max_study_hours": stg.daily_max_study_hours,
            "preferred_study_windows_json": stg.preferred_study_windows_json,
            "auto_approve_routine_writes": stg.auto_approve_routine_writes,
        },
        message="Preferences updated."
    )


@router.get("/dashboard", response_model=ApiResponse[Dict[str, Any]])
def get_dashboard(
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Returns overview metrics for dashboard scoped to active student."""
    user_id = user.id if user else 1
    summary = get_dashboard_summary(db, user_id=user_id)
    return ApiResponse(success=True, data=summary)
