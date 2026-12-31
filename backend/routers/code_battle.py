"""Code Battle API Router — Timed Competitive Coding Contests & Anti-Copy Mode."""
from __future__ import annotations

from typing import Any, Dict, List, Optional
import anyio
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.deps import get_db_session, get_optional_current_user
from backend.schemas import ApiResponse
from database.crud import ensure_default_user
from database.models import User
from services.code_battle_service import (
    analyze_submission_with_ai,
    get_attempt_detail,
    get_catalog_summary,
    get_leaderboard,
    list_user_attempts,
    log_integrity_event,
    run_sample_tests_for_problem,
    save_attempt_draft,
    start_battle,
    submit_battle,
)
from services.llm_client import get_user_preferred_provider

router = APIRouter(prefix="/api/v1/code-battle", tags=["Code Battle"])


def _resolve_user_id(db: Session, user: Optional[User]) -> int:
    if user and user.id:
        return user.id
    default_user = ensure_default_user(db)
    return default_user.id if default_user and default_user.id else 1


class StartBattleRequest(BaseModel):
    num_problems: int = Field(default=2, ge=1, le=6)
    difficulty: str = Field(default="low")  # low | medium | high
    language: str = Field(default="python")
    include_online: bool = Field(default=True)
    generation_mode: str = Field(default="smart_mix")  # smart_mix | ai_online
    anti_copy_enabled: bool = Field(default=True)
    custom_time_minutes: Optional[int] = Field(default=None, ge=5, le=240)


class DraftSaveRequest(BaseModel):
    problem_id: int
    language: str
    code: str


class IntegrityEventRequest(BaseModel):
    event_type: str
    detail: Optional[str] = None


class RunSampleRequest(BaseModel):
    problem_id: int
    language: str
    code: str


class SolutionEntry(BaseModel):
    language: str
    code: str


class SubmitBattleRequest(BaseModel):
    solutions: Dict[str, SolutionEntry] = Field(default_factory=dict)
    timed_out: bool = Field(default=False)


class AnalyzeProblemRequest(BaseModel):
    problem_id: int


@router.get("/catalog", response_model=ApiResponse[Dict[str, Any]])
def get_code_battle_catalog(
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    user_id = _resolve_user_id(db, user)
    data = get_catalog_summary(db, user_id)
    return ApiResponse(success=True, data=data)


@router.post("/attempts/start", response_model=ApiResponse[Dict[str, Any]])
async def start_code_battle(
    req: StartBattleRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    user_id = _resolve_user_id(db, user)
    preferred = get_user_preferred_provider(db, user_id)
    try:
        data = await anyio.to_thread.run_sync(
            lambda: start_battle(
                db,
                user_id=user_id,
                num_problems=req.num_problems,
                difficulty=req.difficulty,
                language=req.language,
                include_online=req.include_online,
                generation_mode=req.generation_mode,
                anti_copy_enabled=req.anti_copy_enabled,
                custom_time_minutes=req.custom_time_minutes,
                preferred_provider=preferred,
            )
        )
        return ApiResponse(success=True, data=data, message="Code Battle started!")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/attempts", response_model=ApiResponse[List[Dict[str, Any]]])
def list_code_battles(
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    user_id = _resolve_user_id(db, user)
    return ApiResponse(success=True, data=list_user_attempts(db, user_id))


@router.get("/attempts/{attempt_id}", response_model=ApiResponse[Dict[str, Any]])
def get_code_battle(
    attempt_id: int,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    user_id = _resolve_user_id(db, user)
    try:
        return ApiResponse(success=True, data=get_attempt_detail(db, attempt_id, user_id))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.put("/attempts/{attempt_id}/draft", response_model=ApiResponse[Dict[str, Any]])
def save_code_battle_draft(
    attempt_id: int,
    req: DraftSaveRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    user_id = _resolve_user_id(db, user)
    try:
        res = save_attempt_draft(
            db,
            attempt_id=attempt_id,
            user_id=user_id,
            problem_id=req.problem_id,
            language=req.language,
            code=req.code,
        )
        return ApiResponse(success=True, data=res)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/attempts/{attempt_id}/integrity", response_model=ApiResponse[Dict[str, Any]])
def record_code_battle_integrity(
    attempt_id: int,
    req: IntegrityEventRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    user_id = _resolve_user_id(db, user)
    try:
        res = log_integrity_event(
            db,
            attempt_id=attempt_id,
            user_id=user_id,
            event_type=req.event_type,
            detail=req.detail,
        )
        return ApiResponse(success=True, data=res)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/attempts/{attempt_id}/run-sample", response_model=ApiResponse[Dict[str, Any]])
async def run_battle_sample_tests(
    attempt_id: int,
    req: RunSampleRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    user_id = _resolve_user_id(db, user)
    try:
        res = await anyio.to_thread.run_sync(
            lambda: run_sample_tests_for_problem(
                db,
                attempt_id=attempt_id,
                user_id=user_id,
                problem_id=req.problem_id,
                language=req.language,
                code=req.code,
            )
        )
        return ApiResponse(success=True, data=res)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/attempts/{attempt_id}/submit", response_model=ApiResponse[Dict[str, Any]])
async def submit_code_battle(
    attempt_id: int,
    req: SubmitBattleRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    user_id = _resolve_user_id(db, user)
    payload = {k: {"language": v.language, "code": v.code} for k, v in req.solutions.items()}
    try:
        res = await anyio.to_thread.run_sync(
            lambda: submit_battle(
                db,
                attempt_id=attempt_id,
                user_id=user_id,
                solutions=payload,
                timed_out=req.timed_out,
            )
        )
        return ApiResponse(success=True, data=res, message="Code Battle submitted & graded!")
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/attempts/{attempt_id}/analyze-problem", response_model=ApiResponse[Dict[str, Any]])
async def analyze_battle_problem(
    attempt_id: int,
    req: AnalyzeProblemRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    user_id = _resolve_user_id(db, user)
    preferred = get_user_preferred_provider(db, user_id)
    try:
        res = await anyio.to_thread.run_sync(
            lambda: analyze_submission_with_ai(
                db,
                attempt_id=attempt_id,
                problem_id=req.problem_id,
                user_id=user_id,
                preferred_provider=preferred,
            )
        )
        return ApiResponse(success=True, data=res)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/leaderboard", response_model=ApiResponse[List[Dict[str, Any]]])
def get_code_battle_leaderboard(db: Session = Depends(get_db_session)):
    return ApiResponse(success=True, data=get_leaderboard(db))
