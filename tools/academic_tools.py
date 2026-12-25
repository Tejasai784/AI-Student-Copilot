"""Typed, user-scoped Academic, Scheduling, Execution & Adaptive Tools for Agent 3.0."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session

from database.academic_crud import (
    complete_study_task,
    create_study_plan,
    create_upcoming_exam,
    get_active_study_plan,
    get_exam_attempts,
    get_student_settings,
    get_study_task,
    get_upcoming_exams,
    update_study_task,
)
from database.agent_crud import (
    _scope_user,
    create_reminders_batch,
    create_study_sessions_batch,
    get_study_session_for_user,
    list_study_sessions,
    list_user_reminders,
    update_study_session_record,
)
from database.crud import (
    create_goal,
    create_task,
    get_dashboard_summary,
    get_goal_by_id,
    get_goals,
    get_memories,
    get_student_profile,
    get_subjects,
    save_memory,
    update_goal_progress,
    update_task_status,
)
from database.database import get_db
from database.models import (
    AcademicCalendarEvent,
    ExamAttempt,
    Goal,
    Reminder,
    StudyPlan,
    StudySession,
    StudyTask,
    Task,
    TimetableSlot,
    utc_now,
)
from rag.retriever import retrieve_chunks
from services.analytics_service import compute_performance, detect_weak_topics
from services.scheduling_service import (
    _local_to_utc,
    _load_user_preferences,
    build_targeted_study_schedule,
    calculate_remaining_study_hours,
    check_schedule_conflicts,
    distribute_study_hours,
    get_available_study_windows,
    plan_missed_session_reschedule,
    prioritize_syllabus_topics,
    resolve_subject_for_user,
)
from tools.registry import BaseTool
from tools.schemas import (
    AvailableHoursInput,
    CheckScheduleConflictsInput,
    CreateRemindersWriteInput,
    CreateStudyPlanWriteInput,
    CreateStudySessionsWriteInput,
    CreateTasksWriteInput,
    DistributeHoursInput,
    EmptyToolArgs,
    GenerateMockTestInput,
    GenerateStudyPlanInput,
    MarkSessionCompletedWriteInput,
    PrioritizeTopicsInput,
    RecommendQuizInput,
    RemainingHoursInput,
    RescheduleMissedInput,
    SemanticSearchInput,
    SubjectLookupInput,
    UpdateGoalProgressWriteInput,
    UpdateStudyRecommendationsInput,
    UpdateStudySessionWriteInput,
    UpdateTasksWriteInput,
    ValidateStudyPlanInput,
)


def _run_scoped(kwargs: Dict[str, Any], fn: Callable[[Session, int], Dict[str, Any]]) -> Dict[str, Any]:
    ctx_db = kwargs.get("_ctx_db")
    raw_uid = kwargs.get("_ctx_user_id")
    user_id = int(raw_uid) if raw_uid is not None else 1
    if ctx_db is not None:
        return fn(ctx_db, user_id)
    with get_db() as db:
        return fn(db, user_id)


def _parse_date_opt(raw: Optional[str]) -> Optional[date]:
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw).strip()[:10])
    except Exception:
        return None


def _can_own_plan(plan: Optional[StudyPlan], user_id: int) -> bool:
    if not plan:
        return False
    return plan.user_id == user_id or (plan.user_id is None and user_id == 1)


def _can_own_goal(goal: Optional[Goal], user_id: int) -> bool:
    if not goal:
        return False
    return goal.user_id == user_id or (goal.user_id is None and user_id == 1)


# ============================================================================
# READ OPERATIONS (13 tools)
# ============================================================================

class GetStudentProfileTool(BaseTool):
    name = "get_student_profile"
    description = "Retrieves the authenticated student's profile details (name, target exam, course, semester, daily goal)."
    category = "read"
    inject_context = True
    args_model = EmptyToolArgs

    def execute(self, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            prof = get_student_profile(db, user_id=user_id)
            if not prof:
                return {"ok": True, "profile": None, "note": "No profile configured yet."}
            return {
                "ok": True,
                "profile": {
                    "id": prof.id,
                    "name": prof.name,
                    "course": prof.course,
                    "branch": prof.branch,
                    "year": prof.year,
                    "semester": prof.semester,
                },
            }
        return _run_scoped(kwargs, _fn)


class GetStudentPreferencesTool(BaseTool):
    name = "get_student_preferences"
    description = "Retrieves the student's study settings (timezone, daily max study hours, preferred windows, provider) and non-sensitive remembered preferences."
    category = "read"
    inject_context = True
    args_model = EmptyToolArgs

    def execute(self, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            prefs = _load_user_preferences(db, user_id)
            settings_row = get_student_settings(db, user_id=user_id)
            mems = get_memories(db, exclude_sensitive=True, user_id=user_id)
            return {
                "ok": True,
                "preferences": {
                    "timezone": prefs["timezone"],
                    "daily_max_study_hours": prefs["daily_max_study_hours"],
                    "preferred_session_minutes": prefs["preferred_session_minutes"],
                    "preferred_study_windows": [
                        {"start_min": s, "end_min": e} for s, e in (prefs.get("preferred_windows") or [])
                    ],
                    "auto_approve_routine_writes": prefs["auto_approve_routine_writes"],
                    "default_answer_style": settings_row.default_answer_style if settings_row else "simple",
                    "default_difficulty": settings_row.default_difficulty if settings_row else "medium",
                    "preferred_provider": settings_row.preferred_provider if settings_row else "gemini",
                },
                "remembered_context": [
                    {"id": m.id, "key": m.key, "value": m.value, "type": m.memory_type}
                    for m in mems[:20]
                ],
            }
        return _run_scoped(kwargs, _fn)


class GetSubjectsTool(BaseTool):
    name = "get_subjects"
    description = "Lists all enrolled subjects/courses for the authenticated student along with topic completion stats."
    category = "read"
    inject_context = True
    args_model = EmptyToolArgs

    def execute(self, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            subjects = get_subjects(db, user_id=user_id)
            items = []
            for s in subjects:
                topics = s.topics or []
                done = sum(1 for t in topics if t.is_completed)
                items.append({
                    "id": s.id,
                    "name": s.name,
                    "code": s.code,
                    "semester": s.semester,
                    "total_topics": len(topics),
                    "completed_topics": done,
                })
            return {"ok": True, "count": len(items), "subjects": items}
        return _run_scoped(kwargs, _fn)


class GetSubjectSyllabusTool(BaseTool):
    name = "get_subject_syllabus"
    description = "Retrieves the syllabus units and topics for a given subject (by subject_id or subject_name such as 'DBMS')."
    category = "read"
    inject_context = True
    args_model = SubjectLookupInput

    def execute(self, subject_id: Optional[int] = None, subject_name: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            subj = resolve_subject_for_user(db, user_id, subject_id=subject_id, subject_query=subject_name)
            if not subj:
                return {
                    "ok": False,
                    "error": f"Subject not found for query id={subject_id}, name='{subject_name}'.",
                    "error_code": "NOT_FOUND",
                }
            units: Dict[int, List[Dict[str, Any]]] = {}
            for t in sorted(subj.topics or [], key=lambda x: (x.unit_number or 1, x.id)):
                units.setdefault(t.unit_number or 1, []).append({
                    "id": t.id,
                    "topic_name": t.topic_name,
                    "is_completed": bool(t.is_completed),
                })
            return {
                "ok": True,
                "subject": {"id": subj.id, "name": subj.name, "code": subj.code},
                "units": [
                    {"unit_number": u, "topics": ts}
                    for u, ts in sorted(units.items())
                ],
                "total_topics": len(subj.topics or []),
            }
        return _run_scoped(kwargs, _fn)


class GetSubjectTopicsTool(BaseTool):
    name = "get_subject_topics"
    description = "Retrieves flat prioritized topics for a subject including weak-topic flags."
    category = "read"
    inject_context = True
    args_model = SubjectLookupInput

    def execute(self, subject_id: Optional[int] = None, subject_name: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            subj = resolve_subject_for_user(db, user_id, subject_id=subject_id, subject_query=subject_name)
            topics = prioritize_syllabus_topics(db, user_id, subj, subject_hint=subject_name or "Academic Study")
            return {
                "ok": True,
                "subject_id": subj.id if subj else None,
                "subject_name": subj.name if subj else (subject_name or "General"),
                "count": len(topics),
                "topics": topics,
            }
        return _run_scoped(kwargs, _fn)


class GetExistingTimetableTool(BaseTool):
    name = "get_existing_timetable"
    description = "Retrieves the student's recurring class/lab timetable slots, upcoming calendar events (holidays/exams), and currently planned study sessions."
    category = "read"
    inject_context = True
    args_model = AvailableHoursInput

    def execute(self, start_date: Optional[str] = None, horizon_days: int = 7, daily_max_hours: Optional[float] = None, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            base = _parse_date_opt(start_date) or date.today()
            end_d = base + timedelta(days=horizon_days - 1)
            slots = _scope_user(db.query(TimetableSlot), TimetableSlot.user_id, user_id).all()
            events = (
                _scope_user(db.query(AcademicCalendarEvent), AcademicCalendarEvent.user_id, user_id)
                .filter(
                    AcademicCalendarEvent.start_date <= end_d,
                    or_(AcademicCalendarEvent.end_date.is_(None), AcademicCalendarEvent.end_date >= base),
                )
                .all()
            )
            sessions = list_study_sessions(db, user_id=user_id, start_date=base, end_date=end_d)
            return {
                "ok": True,
                "timetable_slots": [
                    {
                        "id": sl.id,
                        "day_of_week": sl.day_of_week,
                        "start_time": sl.start_time,
                        "end_time": sl.end_time,
                        "subject_name": sl.subject_name,
                        "slot_type": sl.slot_type,
                    }
                    for sl in slots
                ],
                "calendar_events": [
                    {
                        "id": ev.id,
                        "title": ev.title,
                        "event_type": ev.event_type,
                        "start_date": ev.start_date.isoformat(),
                        "end_date": ev.end_date.isoformat() if ev.end_date else ev.start_date.isoformat(),
                    }
                    for ev in events
                ],
                "study_sessions": [
                    {
                        "id": s.id,
                        "topic_name": s.topic_name,
                        "session_date": s.session_date.isoformat(),
                        "start_time": s.start_time,
                        "end_time": s.end_time,
                        "duration_minutes": s.duration_minutes,
                        "status": s.status,
                    }
                    for s in sessions
                ],
            }
        return _run_scoped(kwargs, _fn)


class GetAvailableStudyHoursTool(BaseTool):
    name = "get_available_study_hours"
    description = "Calculates conflict-free daily available study hours over a planning window after subtracting classes, exams, holidays, and existing planned sessions."
    category = "read"
    inject_context = True
    args_model = AvailableHoursInput

    def execute(self, start_date: Optional[str] = None, horizon_days: int = 7, daily_max_hours: Optional[float] = None, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            avail = get_available_study_windows(
                db,
                user_id=user_id,
                start_date=_parse_date_opt(start_date),
                horizon_days=horizon_days,
                daily_max_hours_override=daily_max_hours,
            )
            return {"ok": True, **avail}
        return _run_scoped(kwargs, _fn)


class GetPendingTasksTool(BaseTool):
    name = "get_pending_tasks"
    description = "Lists incomplete study tasks from the student's active Study Plan and Goal checklist."
    category = "read"
    inject_context = True
    args_model = EmptyToolArgs

    def execute(self, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            plan = get_active_study_plan(db, user_id=user_id)
            study_tasks = []
            if plan:
                for t in sorted(plan.tasks or [], key=lambda x: (x.scheduled_date, x.priority)):
                    if t.status != "COMPLETED":
                        study_tasks.append({
                            "id": t.id,
                            "plan_id": plan.id,
                            "title": t.title,
                            "topic_name": t.topic_name,
                            "scheduled_date": t.scheduled_date.isoformat(),
                            "duration_minutes": t.duration_minutes,
                            "status": t.status,
                        })
            goal_tasks = []
            for g in get_goals(db, user_id=user_id):
                for t in g.tasks or []:
                    if t.status != "COMPLETED":
                        goal_tasks.append({
                            "id": t.id,
                            "goal_id": g.id,
                            "goal_title": g.title,
                            "title": t.title,
                            "effort_minutes": t.effort_estimate_minutes,
                            "scheduled_date": t.scheduled_date.isoformat() if t.scheduled_date else None,
                            "status": t.status,
                        })
            return {
                "ok": True,
                "study_tasks": study_tasks,
                "goal_tasks": goal_tasks,
                "total_pending": len(study_tasks) + len(goal_tasks),
            }
        return _run_scoped(kwargs, _fn)


class GetUpcomingExamsTool(BaseTool):
    name = "get_upcoming_exams"
    description = "Retrieves the student's scheduled upcoming exams and exam dates."
    category = "read"
    inject_context = True
    args_model = EmptyToolArgs

    def execute(self, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            rows = get_upcoming_exams(db, include_past=False, user_id=user_id)
            return {
                "ok": True,
                "count": len(rows),
                "exams": [
                    {
                        "id": e.id,
                        "subject_id": e.subject_id,
                        "subject_name": e.subject.name if e.subject else "General",
                        "title": e.title,
                        "exam_date": e.exam_date.isoformat(),
                        "notes": e.notes,
                    }
                    for e in rows
                ],
            }
        return _run_scoped(kwargs, _fn)


class GetStudyProgressTool(BaseTool):
    name = "get_study_progress"
    description = "Returns verified student study progress: completed vs planned session hours, syllabus completion, and assessment averages."
    category = "read"
    inject_context = True
    args_model = RemainingHoursInput

    def execute(self, subject_id: Optional[int] = None, plan_id: Optional[int] = None, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            summary = get_dashboard_summary(db, user_id=user_id)
            hours = calculate_remaining_study_hours(db, user_id=user_id, subject_id=subject_id, plan_id=plan_id)
            return {"ok": True, "dashboard": summary, "study_hours": hours}
        return _run_scoped(kwargs, _fn)


class GetWeakTopicsTool(BaseTool):
    name = "get_weak_topics"
    description = "Identifies verified weak topics from graded quizzes and mock exams with accuracy percentages."
    category = "read"
    inject_context = True
    args_model = EmptyToolArgs

    def execute(self, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            weak = detect_weak_topics(db, user_id=user_id)
            return {"ok": True, "count": len(weak), "weak_topics": weak}
        return _run_scoped(kwargs, _fn)


class SearchStudyMaterialsTool(BaseTool):
    name = "search_study_materials"
    description = "Searches the authenticated student's uploaded PDFs, notes, and slides for relevant academic content and citations."
    category = "read"
    inject_context = True
    args_model = SemanticSearchInput

    def execute(
        self,
        query: str,
        top_k: int = 4,
        subject_id: Optional[int] = None,
        unit_number: Optional[int] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            res = retrieve_chunks(
                query=query,
                top_k=top_k,
                subject_id=subject_id,
                unit_number=unit_number,
                user_id=user_id,
                db=db,
            )
            matches = [
                {
                    "document_id": c.get("document_id"),
                    "filename": c.get("filename"),
                    "page_number": c.get("page_number"),
                    "unit_number": c.get("unit_number"),
                    "score": c.get("score"),
                    "content": c.get("content", ""),
                }
                for c in res.chunks
            ]
            return {"ok": True, "query": query, "count": len(matches), "matches": matches}
        return _run_scoped(kwargs, _fn)


class GetLearningHistoryTool(BaseTool):
    name = "get_learning_history"
    description = "Retrieves verified past exam/quiz attempts and recently completed study sessions."
    category = "read"
    inject_context = True
    args_model = EmptyToolArgs

    def execute(self, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            all_attempts = get_exam_attempts(db, user_id=user_id)[:20]
            exams = [a for a in all_attempts if (a.exam_kind or "").upper() != "QUIZ"][:10]
            quizzes = [a for a in all_attempts if (a.exam_kind or "").upper() == "QUIZ"][:10]
            completed_sessions = list_study_sessions(db, user_id=user_id, status="COMPLETED")[-10:]
            return {
                "ok": True,
                "exam_attempts": [
                    {
                        "id": a.id,
                        "title": a.title,
                        "status": a.status,
                        "accuracy": a.accuracy,
                        "score": a.total_score,
                        "max_score": a.max_score,
                    }
                    for a in exams
                ],
                "quiz_attempts": [
                    {
                        "id": q.id,
                        "title": q.title,
                        "status": q.status,
                        "accuracy": q.accuracy,
                        "score": q.total_score,
                        "max_score": q.max_score,
                    }
                    for q in quizzes
                ],
                "completed_sessions": [
                    {
                        "id": s.id,
                        "topic_name": s.topic_name,
                        "session_date": s.session_date.isoformat(),
                        "duration_minutes": s.duration_minutes,
                    }
                    for s in completed_sessions
                ],
            }
        return _run_scoped(kwargs, _fn)


# ============================================================================
# PLANNING OPERATIONS (7 tools)
# ============================================================================

class GenerateStudyPlanTool(BaseTool):
    name = "generate_study_plan"
    description = "Deterministically builds and validates a conflict-free study plan proposal (sessions, daily tasks, reminders) matching exact target hours against the student's timetable and syllabus without mutating the database."
    category = "planning"
    inject_context = True
    args_model = GenerateStudyPlanInput

    def execute(
        self,
        subject_id: Optional[int] = None,
        subject_name: Optional[str] = None,
        target_hours: float = 10.0,
        horizon_days: int = 7,
        start_date: Optional[str] = None,
        daily_max_hours: Optional[float] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            return build_targeted_study_schedule(
                db,
                user_id=user_id,
                subject_id=subject_id,
                subject_name=subject_name,
                target_hours=target_hours,
                horizon_days=horizon_days,
                start_date=_parse_date_opt(start_date),
                daily_max_hours_override=daily_max_hours,
            )
        return _run_scoped(kwargs, _fn)


class DistributeStudyHoursTool(BaseTool):
    name = "distribute_study_hours"
    description = "Splits an exact target number of study hours across prioritized syllabus topics for a subject."
    category = "planning"
    inject_context = True
    args_model = DistributeHoursInput

    def execute(
        self,
        target_hours: float,
        subject_id: Optional[int] = None,
        subject_name: Optional[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            subj = resolve_subject_for_user(db, user_id, subject_id=subject_id, subject_query=subject_name)
            topics = prioritize_syllabus_topics(db, user_id, subj, subject_hint=subject_name or "Academic Study")
            allocs = distribute_study_hours(topics, int(round(target_hours * 60)))
            return {
                "ok": True,
                "subject_name": subj.name if subj else (subject_name or "Academic Study"),
                "target_hours": target_hours,
                "total_allocated_minutes": sum(a["allocated_minutes"] for a in allocs),
                "allocations": allocs,
            }
        return _run_scoped(kwargs, _fn)


class PrioritizeSyllabusTopicsTool(BaseTool):
    name = "prioritize_syllabus_topics"
    description = "Orders subject syllabus topics by exam weakness priority, incomplete status, and unit progression."
    category = "planning"
    inject_context = True
    args_model = PrioritizeTopicsInput

    def execute(self, subject_id: Optional[int] = None, subject_name: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            subj = resolve_subject_for_user(db, user_id, subject_id=subject_id, subject_query=subject_name)
            ranked = prioritize_syllabus_topics(db, user_id, subj, subject_hint=subject_name or "Academic Study")
            return {"ok": True, "count": len(ranked), "topics": ranked}
        return _run_scoped(kwargs, _fn)


class CheckScheduleConflictsTool(BaseTool):
    name = "check_schedule_conflicts"
    description = "Checks proposed study sessions against existing college classes, labs, holidays, exams, and other study sessions."
    category = "planning"
    inject_context = True
    args_model = CheckScheduleConflictsInput

    def execute(
        self,
        sessions: List[Dict[str, Any]],
        horizon_days: int = 7,
        start_date: Optional[str] = None,
        daily_max_hours: Optional[float] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            avail = get_available_study_windows(
                db,
                user_id=user_id,
                start_date=_parse_date_opt(start_date),
                horizon_days=horizon_days,
                daily_max_hours_override=daily_max_hours,
            )
            conflicts = check_schedule_conflicts(sessions, avail)
            return {"ok": len(conflicts) == 0, "conflict_count": len(conflicts), "conflicts": conflicts}
        return _run_scoped(kwargs, _fn)


class ValidateStudyPlanTool(BaseTool):
    name = "validate_study_plan"
    description = "Validates that proposed study sessions match the exact requested duration, stay conflict-free, and obey daily limits."
    category = "planning"
    inject_context = True
    args_model = ValidateStudyPlanInput

    def execute(
        self,
        sessions: List[Dict[str, Any]],
        target_hours: float,
        horizon_days: int = 7,
        daily_max_hours: Optional[float] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            target_min = int(round(float(target_hours) * 60))
            actual_min = sum(int(s.get("duration_minutes", 0)) for s in sessions)
            avail = get_available_study_windows(
                db,
                user_id=user_id,
                horizon_days=horizon_days,
                daily_max_hours_override=daily_max_hours,
            )
            conflicts = check_schedule_conflicts(sessions, avail)
            cap_min = int(round(avail["daily_max_study_hours"] * 60))
            day_totals: Dict[str, int] = {}
            for s in sessions:
                d_key = str(s.get("session_date", ""))[:10]
                day_totals[d_key] = day_totals.get(d_key, 0) + int(s.get("duration_minutes", 0))
            cap_violations = [
                f"{d_str}: {mins / 60:.2f}h exceeds daily limit {cap_min / 60:.2f}h"
                for d_str, mins in day_totals.items()
                if mins > cap_min
            ]
            issues = []
            if actual_min != target_min:
                issues.append(f"Planned minutes ({actual_min}) != requested target ({target_min}).")
            issues.extend(conflicts)
            issues.extend(cap_violations)
            return {
                "ok": len(issues) == 0,
                "valid": len(issues) == 0,
                "requested_minutes": target_min,
                "actual_minutes": actual_min,
                "conflicts": conflicts,
                "cap_violations": cap_violations,
                "issues": issues,
            }
        return _run_scoped(kwargs, _fn)


class CalculateRemainingStudyHoursTool(BaseTool):
    name = "calculate_remaining_study_hours"
    description = "Calculates verified planned, completed, missed, and remaining study hours from persisted StudySession records."
    category = "planning"
    inject_context = True
    args_model = RemainingHoursInput

    def execute(self, subject_id: Optional[int] = None, plan_id: Optional[int] = None, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            res = calculate_remaining_study_hours(db, user_id=user_id, subject_id=subject_id, plan_id=plan_id)
            return {"ok": True, **res}
        return _run_scoped(kwargs, _fn)


class GenerateRevisionScheduleTool(BaseTool):
    name = "generate_revision_schedule"
    description = "Builds a targeted revision schedule prioritizing verified weak topics and incomplete syllabus units inside free study slots."
    category = "planning"
    inject_context = True
    args_model = GenerateStudyPlanInput

    def execute(
        self,
        subject_id: Optional[int] = None,
        subject_name: Optional[str] = None,
        target_hours: float = 6.0,
        horizon_days: int = 5,
        start_date: Optional[str] = None,
        daily_max_hours: Optional[float] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            proposal = build_targeted_study_schedule(
                db,
                user_id=user_id,
                subject_id=subject_id,
                subject_name=subject_name,
                target_hours=target_hours,
                horizon_days=horizon_days,
                start_date=_parse_date_opt(start_date),
                daily_max_hours_override=daily_max_hours,
            )
            proposal["mode"] = "revision"
            return proposal
        return _run_scoped(kwargs, _fn)


# ============================================================================
# EXECUTION OPERATIONS (8 tools, approval-gated)
# ============================================================================

class CreateStudyPlanWriteTool(BaseTool):
    name = "create_study_plan"
    description = "Persists a validated StudyPlan along with its conflict-free StudySessions, daily StudyTasks, and Reminders."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = CreateStudyPlanWriteInput

    def execute(
        self,
        target_hours: float,
        horizon_days: int = 7,
        subject_id: Optional[int] = None,
        subject_name: Optional[str] = None,
        title: Optional[str] = None,
        sessions: Optional[List[Dict[str, Any]]] = None,
        goal_id: Optional[int] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            subj = resolve_subject_for_user(db, user_id, subject_id=subject_id, subject_query=subject_name)
            resolved_sid = subj.id if subj else subject_id
            resolved_name = subj.name if subj else (subject_name or "Academic Study")

            proposal = build_targeted_study_schedule(
                db,
                user_id=user_id,
                subject_id=resolved_sid,
                subject_name=resolved_name,
                target_hours=target_hours,
                horizon_days=horizon_days,
            )

            use_sessions = sessions if sessions else proposal.get("sessions", [])
            if not use_sessions:
                return {
                    "ok": False,
                    "error": proposal.get("conflict_reason") or "Unable to generate valid sessions.",
                    "error_code": "SCHEDULE_INFEASIBLE",
                    "proposal": proposal,
                }

            # Re-verify conflicts + exact duration before persisting anything
            avail = get_available_study_windows(db, user_id=user_id, horizon_days=horizon_days)
            conflicts = check_schedule_conflicts(use_sessions, avail)
            if conflicts:
                return {
                    "ok": False,
                    "error": f"Schedule conflict detected: {'; '.join(conflicts[:3])}",
                    "error_code": "SCHEDULE_CONFLICT",
                    "conflicts": conflicts,
                }
            planned_min = sum(int(s["duration_minutes"]) for s in use_sessions)
            target_min = int(round(float(target_hours) * 60))
            if planned_min != target_min:
                return {
                    "ok": False,
                    "error": f"Total planned minutes ({planned_min}) does not equal requested target ({target_min}).",
                    "error_code": "DURATION_MISMATCH",
                }

            # Build aligned daily tasks with Python date objects
            tasks_in = proposal.get("tasks", [])
            if sessions:
                by_day: Dict[str, List[Dict[str, Any]]] = {}
                for s in use_sessions:
                    by_day.setdefault(str(s["session_date"])[:10], []).append(s)
                tasks_in = [
                    {
                        "subject_id": s_list[0].get("subject_id") or resolved_sid,
                        "title": f"Day {idx} ({resolved_name}): {s_list[0].get('topic_name', 'Study')}"[:255],
                        "task_type": "STUDY",
                        "topic_name": s_list[0].get("topic_name"),
                        "unit_number": s_list[0].get("unit_number"),
                        "scheduled_date": d_str,
                        "duration_minutes": sum(int(x["duration_minutes"]) for x in s_list),
                        "priority": 1 if idx <= 2 else 2,
                    }
                    for idx, (d_str, s_list) in enumerate(sorted(by_day.items()), start=1)
                ]

            tasks_for_db = []
            for t in tasks_in:
                sd = t.get("scheduled_date")
                sd_date = date.fromisoformat(str(sd)[:10]) if not isinstance(sd, date) else sd
                tasks_for_db.append({
                    **t,
                    "subject_id": t.get("subject_id") or resolved_sid,
                    "scheduled_date": sd_date,
                })

            plan_title = title or f"{resolved_name} — {target_hours:g}h / {horizon_days}-Day Autonomous Study Plan"
            plan = create_study_plan(
                db,
                title=plan_title,
                horizon=f"{horizon_days}_DAYS",
                tasks=tasks_for_db,
                exam_focus=resolved_name,
                notes=f"Scheduled {target_hours:g} hours ({planned_min} min) conflict-free.",
                archive_previous=True,
                user_id=user_id,
            )

            # Create optional linked Goal if caller did not pass one
            linked_goal_id = goal_id
            if linked_goal_id is None:
                goal_row = create_goal(
                    db,
                    title=plan_title,
                    objective=f"Complete {target_hours:g} hours of {resolved_name} over {horizon_days} days.",
                    subject_id=resolved_sid,
                    user_id=user_id,
                )
                linked_goal_id = goal_row.id
                for idx_t, t in enumerate(tasks_for_db):
                    create_task(
                        db,
                        goal_id=linked_goal_id,
                        title=t["title"],
                        description=t.get("notes"),
                        agent_assigned="Study Agent",
                        effort_estimate_minutes=int(t.get("duration_minutes", 60)),
                        scheduled_date=t["scheduled_date"],
                        order_index=idx_t,
                    )

            created_sessions = create_study_sessions_batch(
                db,
                user_id=user_id,
                sessions_data=[
                    {**s, "subject_id": s.get("subject_id") or resolved_sid}
                    for s in use_sessions
                ],
                plan_id=plan.id,
                goal_id=linked_goal_id,
                archive_previous_for_subject=resolved_sid,
            )

            prefs = _load_user_preferences(db, user_id)
            tz_name = prefs["timezone"]
            task_by_date: Dict[str, int] = {
                t.scheduled_date.isoformat(): t.id for t in (plan.tasks or [])
            }
            reminders_payload = []
            for sess_row in created_sessions:
                rem_dt = _local_to_utc(sess_row.session_date, sess_row.start_time, tz_name, subtract_minutes=15)
                reminders_payload.append({
                    "study_session_id": sess_row.id,
                    "study_task_id": task_by_date.get(sess_row.session_date.isoformat()),
                    "title": f"Study {resolved_name}: {sess_row.topic_name} ({sess_row.start_time}-{sess_row.end_time})"[:255],
                    "remind_at": rem_dt,
                    "channel": "in_app",
                    "status": "PENDING",
                })
            created_reminders = create_reminders_batch(db, user_id=user_id, reminders_data=reminders_payload)

            return {
                "ok": True,
                "study_plan_id": plan.id,
                "goal_id": linked_goal_id,
                "title": plan.title,
                "subject_id": resolved_sid,
                "subject_name": resolved_name,
                "sessions_created": len(created_sessions),
                "session_ids": [s.id for s in created_sessions],
                "tasks_created": len(plan.tasks or []),
                "task_ids": [t.id for t in (plan.tasks or [])],
                "reminders_created": len(created_reminders),
                "reminder_ids": [r.id for r in created_reminders],
                "total_planned_minutes": sum(s.duration_minutes for s in created_sessions),
                "total_planned_hours": round(sum(s.duration_minutes for s in created_sessions) / 60.0, 2),
                "links": {
                    "planner": "/planner",
                    "goals": "/goals",
                    "calendar": "/calendar",
                },
            }
        return _run_scoped(kwargs, _fn)


class CreateStudySessionsWriteTool(BaseTool):
    name = "create_study_sessions"
    description = "Saves conflict-checked study session blocks to the student's persistent study schedule."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = CreateStudySessionsWriteInput

    def execute(
        self,
        sessions: List[Dict[str, Any]],
        plan_id: Optional[int] = None,
        goal_id: Optional[int] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            avail = get_available_study_windows(db, user_id=user_id, horizon_days=14)
            conflicts = check_schedule_conflicts(sessions, avail)
            if conflicts:
                return {"ok": False, "error": "; ".join(conflicts[:3]), "error_code": "SCHEDULE_CONFLICT"}
            created = create_study_sessions_batch(
                db, user_id=user_id, sessions_data=sessions, plan_id=plan_id, goal_id=goal_id
            )
            return {
                "ok": True,
                "sessions_created": len(created),
                "session_ids": [s.id for s in created],
                "total_minutes": sum(s.duration_minutes for s in created),
            }
        return _run_scoped(kwargs, _fn)


class UpdateStudySessionWriteTool(BaseTool):
    name = "update_study_session"
    description = "Updates an existing study session's status, date, start/end time, or notes cleanly without duplicating it."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = UpdateStudySessionWriteInput

    def execute(
        self,
        session_id: int,
        status: Optional[str] = None,
        session_date: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        duration_minutes: Optional[int] = None,
        notes: Optional[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            parsed_d = _parse_date_opt(session_date)
            row = update_study_session_record(
                db,
                session_id,
                user_id,
                status=status,
                session_date=parsed_d,
                start_time=start_time,
                end_time=end_time,
                duration_minutes=duration_minutes,
                notes=notes,
            )
            if not row:
                return {"ok": False, "error": f"StudySession #{session_id} not found.", "error_code": "NOT_FOUND"}
            # Sync linked reminders when date/time updated
            if parsed_d is not None or start_time is not None:
                prefs = _load_user_preferences(db, user_id)
                new_rem = _local_to_utc(row.session_date, row.start_time, prefs["timezone"], subtract_minutes=15)
                rems = db.query(Reminder).filter(Reminder.study_session_id == row.id, Reminder.user_id == user_id).all()
                for r in rems:
                    r.remind_at = new_rem
                    r.status = "PENDING"
            db.flush()
            return {
                "ok": True,
                "session": {
                    "id": row.id,
                    "topic_name": row.topic_name,
                    "session_date": row.session_date.isoformat(),
                    "start_time": row.start_time,
                    "end_time": row.end_time,
                    "duration_minutes": row.duration_minutes,
                    "status": row.status,
                },
            }
        return _run_scoped(kwargs, _fn)


class CreateTasksWriteTool(BaseTool):
    name = "create_tasks"
    description = "Creates study tasks linked to the active StudyPlan or an academic Goal."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = CreateTasksWriteInput

    def execute(
        self,
        tasks: List[Dict[str, Any]],
        subject_id: Optional[int] = None,
        plan_id: Optional[int] = None,
        goal_id: Optional[int] = None,
        goal_title: Optional[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            created_task_ids: List[int] = []
            created_goal_task_ids: List[int] = []

            target_plan = None
            if plan_id:
                cand = db.query(StudyPlan).filter(StudyPlan.id == plan_id).first()
                if not _can_own_plan(cand, user_id):
                    return {"ok": False, "error": "StudyPlan not accessible.", "error_code": "FORBIDDEN"}
                target_plan = cand
            else:
                target_plan = get_active_study_plan(db, user_id=user_id)

            target_goal_id = goal_id
            if target_goal_id:
                g = get_goal_by_id(db, target_goal_id)
                if not _can_own_goal(g, user_id):
                    return {"ok": False, "error": "Goal not accessible.", "error_code": "FORBIDDEN"}
            elif goal_title:
                g = create_goal(db, title=goal_title, subject_id=subject_id, user_id=user_id)
                target_goal_id = g.id

            if target_plan is None and target_goal_id is None:
                # Create lightweight active StudyPlan container so tasks are persisted and visible in Planner
                tasks_db = []
                for t in tasks:
                    sd = _parse_date_opt(t.get("scheduled_date")) or date.today()
                    tasks_db.append({
                        "subject_id": t.get("subject_id") or subject_id,
                        "title": str(t["title"])[:255],
                        "task_type": t.get("task_type", "STUDY"),
                        "topic_name": t.get("topic_name"),
                        "unit_number": t.get("unit_number"),
                        "scheduled_date": sd,
                        "duration_minutes": int(t.get("estimated_minutes") or t.get("duration_minutes") or 45),
                        "priority": int(t.get("priority", 2)),
                        "notes": t.get("notes"),
                    })
                target_plan = create_study_plan(
                    db,
                    title=goal_title or "Autonomous Study Tasks",
                    horizon="WEEKLY",
                    tasks=tasks_db,
                    user_id=user_id,
                )
                created_task_ids = [st.id for st in target_plan.tasks]
            else:
                for idx, t in enumerate(tasks):
                    sd = _parse_date_opt(t.get("scheduled_date")) or date.today()
                    dur = int(t.get("estimated_minutes") or t.get("duration_minutes") or 45)
                    if target_plan is not None:
                        st = StudyTask(
                            plan_id=target_plan.id,
                            subject_id=t.get("subject_id") or subject_id,
                            title=str(t["title"])[:255],
                            task_type=t.get("task_type", "STUDY"),
                            topic_name=t.get("topic_name"),
                            unit_number=t.get("unit_number"),
                            scheduled_date=sd,
                            duration_minutes=dur,
                            priority=int(t.get("priority", 2)),
                            notes=t.get("notes"),
                        )
                        db.add(st)
                        db.flush()
                        created_task_ids.append(st.id)
                    if target_goal_id is not None:
                        gt = create_task(
                            db,
                            goal_id=target_goal_id,
                            title=str(t["title"])[:255],
                            description=t.get("notes"),
                            effort_estimate_minutes=dur,
                            scheduled_date=sd,
                            order_index=idx,
                        )
                        created_goal_task_ids.append(gt.id)

            return {
                "ok": True,
                "study_plan_id": target_plan.id if target_plan else None,
                "goal_id": target_goal_id,
                "study_task_ids": created_task_ids,
                "goal_task_ids": created_goal_task_ids,
                "tasks_created": max(len(created_task_ids), len(created_goal_task_ids)),
            }
        return _run_scoped(kwargs, _fn)


class UpdateTasksWriteTool(BaseTool):
    name = "update_tasks"
    description = "Marks a StudyTask or Goal Task completed/pending or updates its scheduled date with strict ownership validation."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = UpdateTasksWriteInput

    def execute(
        self,
        task_id: Optional[int] = None,
        goal_task_id: Optional[int] = None,
        is_completed: bool = True,
        scheduled_date: Optional[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            if task_id is not None:
                st = get_study_task(db, task_id)
                if not st or not _can_own_plan(st.plan, user_id):
                    return {"ok": False, "error": f"StudyTask #{task_id} not found.", "error_code": "NOT_FOUND"}
                if scheduled_date:
                    st = update_study_task(db, task_id, scheduled_date=_parse_date_opt(scheduled_date))
                st = complete_study_task(db, task_id, completed=is_completed)
                return {"ok": True, "study_task_id": st.id, "status": st.status}

            if goal_task_id is not None:
                gt = db.query(Task).filter(Task.id == goal_task_id).first()
                if not gt or (gt.goal and not _can_own_goal(gt.goal, user_id)):
                    return {"ok": False, "error": f"Goal Task #{goal_task_id} not found.", "error_code": "NOT_FOUND"}
                if scheduled_date:
                    gt.scheduled_date = _parse_date_opt(scheduled_date)
                gt = update_task_status(db, goal_task_id, "COMPLETED" if is_completed else "PENDING")
                return {"ok": True, "goal_task_id": gt.id, "status": gt.status}

            return {"ok": False, "error": "Provide task_id or goal_task_id.", "error_code": "INVALID_ARGUMENTS"}
        return _run_scoped(kwargs, _fn)


class CreateRemindersWriteTool(BaseTool):
    name = "create_reminders"
    description = "Creates persistent study reminders linked to the student and optional StudySessions."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = CreateRemindersWriteInput

    def execute(self, reminders: List[Dict[str, Any]], **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            payload = []
            for r in reminders:
                sid = r.get("session_id") or r.get("study_session_id")
                if sid is not None:
                    sess = get_study_session_for_user(db, int(sid), user_id)
                    if not sess:
                        return {"ok": False, "error": f"StudySession #{sid} not accessible.", "error_code": "FORBIDDEN"}
                payload.append({
                    "title": r["title"],
                    "remind_at": r["remind_at"],
                    "study_session_id": sid,
                    "study_task_id": r.get("study_task_id"),
                    "channel": r.get("channel", "in_app"),
                    "status": "PENDING",
                })
            rows = create_reminders_batch(db, user_id=user_id, reminders_data=payload)
            return {"ok": True, "reminders_created": len(rows), "reminder_ids": [x.id for x in rows]}
        return _run_scoped(kwargs, _fn)


class UpdateGoalProgressWriteTool(BaseTool):
    name = "update_goal_progress"
    description = "Recomputes academic goal completion progress from verified completed tasks and study sessions."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = UpdateGoalProgressWriteInput

    def execute(self, goal_id: Optional[int] = None, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            updated = []
            goals = [get_goal_by_id(db, goal_id)] if goal_id else get_goals(db, user_id=user_id)
            for g in goals:
                if not g or not _can_own_goal(g, user_id):
                    continue
                res = update_goal_progress(db, g.id)
                if res:
                    updated.append({"goal_id": res.id, "title": res.title, "progress_percentage": res.progress_percentage, "status": res.status})
            return {"ok": True, "updated_count": len(updated), "goals": updated}
        return _run_scoped(kwargs, _fn)


class MarkStudySessionCompletedWriteTool(BaseTool):
    name = "mark_study_session_completed"
    description = "Records verified completion of a StudySession and synchronizes linked task & goal progress."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = MarkSessionCompletedWriteInput

    def execute(self, session_id: int, notes: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            sess = update_study_session_record(db, session_id, user_id, status="COMPLETED", notes=notes)
            if not sess:
                return {"ok": False, "error": f"StudySession #{session_id} not found.", "error_code": "NOT_FOUND"}
            # Sync linked plan task for the same day/topic if all sessions that day completed
            if sess.plan_id:
                same_day = list_study_sessions(db, user_id=user_id, plan_id=sess.plan_id)
                day_rows = [x for x in same_day if x.session_date == sess.session_date]
                if day_rows and all(x.status == "COMPLETED" for x in day_rows):
                    for st in db.query(StudyTask).filter(
                        StudyTask.plan_id == sess.plan_id,
                        StudyTask.scheduled_date == sess.session_date,
                    ).all():
                        complete_study_task(db, st.id, completed=True)
            if sess.goal_id:
                update_goal_progress(db, sess.goal_id)
            hours = calculate_remaining_study_hours(db, user_id=user_id, plan_id=sess.plan_id)
            return {
                "ok": True,
                "session_id": sess.id,
                "status": sess.status,
                "hours_summary": hours,
            }
        return _run_scoped(kwargs, _fn)


# ============================================================================
# ADAPTIVE OPERATIONS (7 tools)
# ============================================================================

class AnalyzeMissedTasksTool(BaseTool):
    name = "analyze_missed_tasks"
    description = "Inspects MISSED or overdue PLANNED study sessions and overdue incomplete tasks without fabricating completions."
    category = "adaptive"
    inject_context = True
    args_model = RemainingHoursInput

    def execute(self, subject_id: Optional[int] = None, plan_id: Optional[int] = None, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            today = date.today()
            sessions = list_study_sessions(db, user_id=user_id, subject_id=subject_id, plan_id=plan_id)
            missed = [
                s for s in sessions
                if s.status == "MISSED" or (s.status == "PLANNED" and s.session_date < today)
            ]
            plan = get_active_study_plan(db, user_id=user_id)
            overdue_tasks = []
            if plan:
                overdue_tasks = [
                    {
                        "id": t.id,
                        "title": t.title,
                        "scheduled_date": t.scheduled_date.isoformat(),
                        "duration_minutes": t.duration_minutes,
                    }
                    for t in (plan.tasks or [])
                    if t.status != "COMPLETED" and t.scheduled_date < today
                ]
            return {
                "ok": True,
                "missed_sessions_count": len(missed),
                "missed_minutes": sum(s.duration_minutes for s in missed),
                "missed_sessions": [
                    {
                        "id": s.id,
                        "topic_name": s.topic_name,
                        "session_date": s.session_date.isoformat(),
                        "start_time": s.start_time,
                        "end_time": s.end_time,
                        "duration_minutes": s.duration_minutes,
                        "status": s.status,
                    }
                    for s in missed
                ],
                "overdue_tasks": overdue_tasks,
            }
        return _run_scoped(kwargs, _fn)


class AnalyzeLearningProgressTool(BaseTool):
    name = "analyze_learning_progress"
    description = "Combines assessment performance analytics with verified completed vs planned study hours."
    category = "adaptive"
    inject_context = True
    args_model = RemainingHoursInput

    def execute(self, subject_id: Optional[int] = None, plan_id: Optional[int] = None, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            perf = compute_performance(db, user_id=user_id)
            hours = calculate_remaining_study_hours(db, user_id=user_id, subject_id=subject_id, plan_id=plan_id)
            return {"ok": True, "performance": perf, "study_hours": hours}
        return _run_scoped(kwargs, _fn)


class IdentifyWeakTopicsTool(BaseTool):
    name = "identify_weak_topics"
    description = "Aggregates weak academic topics from both mock exams and practice quizzes with remediation actions."
    category = "adaptive"
    inject_context = True
    args_model = EmptyToolArgs

    def execute(self, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            exam_weak = detect_weak_topics(db, user_id=user_id)
            q_attempts = [
                a for a in get_exam_attempts(db, user_id=user_id)
                if a.status in {"SUBMITTED", "EXPIRED"} and (a.exam_kind or "").upper() == "QUIZ"
            ][:15]
            low_quizzes = [
                {
                    "subject_id": qa.subject_id,
                    "topic_name": qa.title or "Quiz Topic",
                    "accuracy": round(float(qa.accuracy or 0), 1),
                    "priority": "HIGH" if (qa.accuracy or 0) < 40 else "MEDIUM",
                    "reason": f"Low practice quiz score ({(qa.accuracy or 0):.0f}%)",
                    "recommended_action": f"Review {qa.title or 'topic'} notes and retake a targeted quiz.",
                }
                for qa in q_attempts
                if (qa.accuracy or 0) < 60.0 and qa.title
            ]
            seen = {w["topic_name"].strip().lower() for w in exam_weak}
            merged = list(exam_weak)
            for lq in low_quizzes:
                if lq["topic_name"].strip().lower() not in seen:
                    seen.add(lq["topic_name"].strip().lower())
                    merged.append(lq)
            return {"ok": True, "count": len(merged), "weak_topics": merged}
        return _run_scoped(kwargs, _fn)


class RescheduleMissedSessionsTool(BaseTool):
    name = "reschedule_missed_sessions"
    description = "Finds conflict-free replacement windows for missed study sessions and optionally updates existing StudySessions, StudyTasks, and Reminders without duplicating records."
    category = "adaptive"
    inject_context = True
    args_model = RescheduleMissedInput

    def execute(
        self,
        session_id: Optional[int] = None,
        subject_id: Optional[int] = None,
        horizon_days: int = 7,
        apply_changes: bool = False,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            plan_res = plan_missed_session_reschedule(
                db, user_id=user_id, session_id=session_id, subject_id=subject_id, horizon_days=horizon_days
            )
            if not plan_res.get("ok") or not plan_res.get("has_missed") or not apply_changes:
                return {**plan_res, "applied": False}

            prefs = _load_user_preferences(db, user_id)
            tz_name = prefs["timezone"]
            updated_ids: List[int] = []
            for item in plan_res["reschedules"]:
                old_d = date.fromisoformat(item["old_date"])
                new_d = date.fromisoformat(item["new_date"])
                row = update_study_session_record(
                    db,
                    item["session_id"],
                    user_id,
                    status="PLANNED",
                    session_date=new_d,
                    start_time=item["new_start_time"],
                    end_time=item["new_end_time"],
                    notes=f"Rescheduled adaptively from {item['old_date']} {item['old_time']}.",
                )
                if not row:
                    continue
                updated_ids.append(row.id)
                # Update linked reminders on this session (never duplicate)
                rems = db.query(Reminder).filter(Reminder.study_session_id == row.id, Reminder.user_id == user_id).all()
                new_rem_at = _local_to_utc(new_d, item["new_start_time"], tz_name, subtract_minutes=15)
                if rems:
                    for rem in rems:
                        rem.remind_at = new_rem_at
                        rem.status = "PENDING"
                        rem.title = f"Rescheduled: {row.topic_name} ({item['new_start_time']}-{item['new_end_time']})"[:255]
                else:
                    create_reminders_batch(
                        db,
                        user_id=user_id,
                        reminders_data=[{
                            "study_session_id": row.id,
                            "title": f"Rescheduled: {row.topic_name} ({item['new_start_time']}-{item['new_end_time']})"[:255],
                            "remind_at": new_rem_at,
                            "channel": "in_app",
                            "status": "PENDING",
                        }],
                    )
                # Update linked incomplete StudyTask if it shared old_date + topic
                if row.plan_id:
                    for st in db.query(StudyTask).filter(
                        StudyTask.plan_id == row.plan_id,
                        StudyTask.scheduled_date == old_d,
                        StudyTask.status != "COMPLETED",
                    ).all():
                        if not row.topic_name or (st.topic_name and row.topic_name.lower() in st.topic_name.lower()) or (row.topic_name.lower() in st.title.lower()):
                            st.scheduled_date = new_d
            db.flush()
            return {
                **plan_res,
                "applied": True,
                "updated_session_ids": updated_ids,
                "links": {"planner": "/planner", "calendar": "/calendar"},
            }
        return _run_scoped(kwargs, _fn)


class RecommendPracticeQuizTool(BaseTool):
    name = "recommend_practice_quiz"
    description = "Recommends and generates targeted practice quiz questions for a student's weakest topic or requested subject."
    category = "adaptive"
    inject_context = True
    timeout_seconds = 30.0
    args_model = RecommendQuizInput

    def execute(
        self,
        subject_id: Optional[int] = None,
        subject_name: Optional[str] = None,
        topic_name: Optional[str] = None,
        num_questions: int = 5,
        difficulty: str = "medium",
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            subj = resolve_subject_for_user(db, user_id, subject_id=subject_id, subject_query=subject_name)
            chosen_topic = topic_name
            if not chosen_topic:
                weak = detect_weak_topics(db, user_id=user_id)
                for w in weak:
                    if not subj or w["subject_id"] == subj.id:
                        chosen_topic = w["topic_name"]
                        break
            if not chosen_topic and subj and subj.topics:
                chosen_topic = subj.topics[0].topic_name
            chosen_topic = chosen_topic or subject_name or "Core Concepts"

            from tools.quiz_generator import QuizGeneratorTool
            quiz_out = QuizGeneratorTool().execute(
                topic=chosen_topic,
                num_questions=num_questions,
                difficulty=difficulty,
                subject_id=subj.id if subj else subject_id,
                _ctx_db=db,
                _ctx_user_id=user_id,
            )
            return {
                "ok": True,
                "recommended_topic": chosen_topic,
                "subject_id": subj.id if subj else subject_id,
                "subject_name": subj.name if subj else subject_name,
                "difficulty": difficulty,
                "quiz": quiz_out,
                "action_link": "/quizzes",
            }
        return _run_scoped(kwargs, _fn)


class GenerateTargetedMockTestTool(BaseTool):
    name = "generate_targeted_mock_test"
    description = "Designs a targeted mock exam blueprint weighted toward weak topics and uncompleted syllabus units, and optionally schedules an UpcomingExam."
    category = "adaptive"
    inject_context = True
    args_model = GenerateMockTestInput

    def execute(
        self,
        subject_id: Optional[int] = None,
        subject_name: Optional[str] = None,
        duration_minutes: int = 45,
        question_count: int = 10,
        create_exam_record: bool = False,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            subj = resolve_subject_for_user(db, user_id, subject_id=subject_id, subject_query=subject_name)
            ranked = prioritize_syllabus_topics(db, user_id, subj, subject_hint=subject_name or "Academic Course")
            top_topics = ranked[:5]
            per_q = max(1, question_count // max(1, len(top_topics)))
            blueprint = [
                {
                    "topic_name": t["topic_name"],
                    "unit_number": t.get("unit_number"),
                    "question_count": per_q,
                    "is_weak_focus": t["is_weak"],
                }
                for t in top_topics
            ]
            created_exam_id = None
            if create_exam_record and subj is not None:
                ex = create_upcoming_exam(
                    db,
                    subject_id=subj.id,
                    title=f"Targeted Mock Exam: {subj.name}",
                    exam_date=date.today() + timedelta(days=2),
                    notes=f"Agent-recommended {duration_minutes}m mock covering {', '.join(t['topic_name'] for t in top_topics[:3])}",
                )
                created_exam_id = ex.id
            return {
                "ok": True,
                "subject_id": subj.id if subj else subject_id,
                "subject_name": subj.name if subj else (subject_name or "Academic Course"),
                "duration_minutes": duration_minutes,
                "question_count": question_count,
                "blueprint": blueprint,
                "upcoming_exam_id": created_exam_id,
                "action_link": "/exams",
            }
        return _run_scoped(kwargs, _fn)


class UpdateStudyRecommendationsTool(BaseTool):
    name = "update_study_recommendations"
    description = "Updates personalized non-sensitive study focus recommendations stored for the student based on verified progress and weak topics."
    category = "adaptive"
    inject_context = True
    args_model = UpdateStudyRecommendationsInput

    def execute(
        self,
        subject_id: Optional[int] = None,
        focus_topic: Optional[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            weak = detect_weak_topics(db, user_id=user_id)
            hours = calculate_remaining_study_hours(db, user_id=user_id, subject_id=subject_id)
            recs: List[str] = []
            if focus_topic:
                recs.append(f"Prioritize targeted revision on '{focus_topic}'.")
            for w in weak[:3]:
                recs.append(f"Remediate '{w['topic_name']}' ({w['accuracy']}% accuracy) with a 5-question practice quiz.")
            if hours["missed_sessions_count" if "missed_sessions_count" in hours else "missed_hours"] > 0:
                recs.append(f"Reschedule {hours['missed_hours']}h of missed study sessions into upcoming free slots.")
            if not recs:
                recs.append("Maintain current study pace and complete scheduled active study sessions.")

            mem = save_memory(
                db,
                key=f"study_recommendations_{subject_id or 'all'}",
                value=" | ".join(recs),
                memory_type="study_preference",
                context="adaptive_agent_3_0",
                importance=4,
                is_sensitive=False,
                user_id=user_id,
            )
            return {
                "ok": True,
                "memory_id": mem.id,
                "recommendations": recs,
                "remaining_study_hours": hours,
            }
        return _run_scoped(kwargs, _fn)


ACADEMIC_TOOLS: List[BaseTool] = [
    # Read (13)
    GetStudentProfileTool(),
    GetStudentPreferencesTool(),
    GetSubjectsTool(),
    GetSubjectSyllabusTool(),
    GetSubjectTopicsTool(),
    GetExistingTimetableTool(),
    GetAvailableStudyHoursTool(),
    GetPendingTasksTool(),
    GetUpcomingExamsTool(),
    GetStudyProgressTool(),
    GetWeakTopicsTool(),
    SearchStudyMaterialsTool(),
    GetLearningHistoryTool(),
    # Planning (7)
    GenerateStudyPlanTool(),
    DistributeStudyHoursTool(),
    PrioritizeSyllabusTopicsTool(),
    CheckScheduleConflictsTool(),
    ValidateStudyPlanTool(),
    CalculateRemainingStudyHoursTool(),
    GenerateRevisionScheduleTool(),
    # Execution (8)
    CreateStudyPlanWriteTool(),
    CreateStudySessionsWriteTool(),
    UpdateStudySessionWriteTool(),
    CreateTasksWriteTool(),
    UpdateTasksWriteTool(),
    CreateRemindersWriteTool(),
    UpdateGoalProgressWriteTool(),
    MarkStudySessionCompletedWriteTool(),
    # Adaptive (7)
    AnalyzeMissedTasksTool(),
    AnalyzeLearningProgressTool(),
    IdentifyWeakTopicsTool(),
    RescheduleMissedSessionsTool(),
    RecommendPracticeQuizTool(),
    GenerateTargetedMockTestTool(),
    UpdateStudyRecommendationsTool(),
]
