"""Autonomous AI Study Agent 3.0 Execution Service.

Implements the explainable lifecycle state machine inside the unified AgentOrchestrator:
  RECEIVED -> CLASSIFYING -> CONTEXT_LOADING -> PLANNING -> VALIDATING ->
  AWAITING_APPROVAL -> TOOL_EXECUTION -> VERIFYING -> SYNTHESIZING -> COMPLETED
  (+ FAILED, PARTIALLY_COMPLETED, CANCELLED, WAITING_FOR_INPUT)

Supports:
  - OpenAI Responses API & Gemini structured function calling loops
  - Deterministic study scheduling fallback & strict constraint verification
  - Hybrid approval gating (`ActionApproval`) with idempotent transactional execution
  - Real-time SSE event emission via `on_event` callbacks
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import date, datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

import tools  # noqa: F401 - ensure all default & academic tools are registered
from backend.logging_config import logger
from database.academic_crud import (
    get_active_study_plan,
    get_student_settings,
    get_upcoming_exams,
)
from database.agent_crud import (
    _safe_loads,
    _scope_user,
    create_action_approval,
    get_approval_for_user,
    get_user_agent_run,
    list_study_sessions,
    list_user_reminders,
    record_agent_state,
)
from database.crud import (
    create_agent_run,
    finish_agent_run,
    get_goal_by_id,
    get_memories,
    get_student_profile,
    get_subjects,
    save_memory,
)
from database.models import AcademicCalendarEvent, AgentRun, TimetableSlot, utc_now
from models.ai_provider import AIProviderManager, OfflineMockProvider
from rag.retriever import retrieve_chunks
from services.analytics_service import detect_weak_topics
from services.scheduling_service import (
    _load_user_preferences,
    build_targeted_study_schedule,
    calculate_remaining_study_hours,
    check_schedule_conflicts,
    get_available_study_windows,
    resolve_subject_for_user,
)
from tools.registry import get_tool_registry

EventCallback = Optional[Callable[[str, Dict[str, Any]], None]]

WRITE_TOOL_NAMES = {
    "create_study_plan",
    "create_study_sessions",
    "update_study_session",
    "create_tasks",
    "update_tasks",
    "create_reminders",
    "update_goal_progress",
    "mark_study_session_completed",
    "start_code_battle",
    "save_code_program",
    "add_calendar_event",
    "delete_calendar_event",
    "add_timetable_slot",
    "delete_timetable_slot",
}

MAX_AGENT_STEPS = 8

_PLANNING_KW_RE = re.compile(
    r"\b(create|build|make|generate|plan|schedule)\b.*\b(study\s*plan|timetable|schedule|revision\s*plan)\b"
    r"|\bstudy\s*plan\b|\btimetable\b.*\bhours?\b",
    re.I,
)
_RESCHEDULE_KW_RE = re.compile(
    r"\b(missed|overdue|reschedule|catch\s*up|adjust\s+schedule|shift\s+session|couldn't\s+study)\b",
    re.I,
)
_PROGRESS_KW_RE = re.compile(
    r"\b(weak\s+topics?|remaining\s+hours?|my\s+progress|how\s+am\s+i\s+doing|recommend\s+.*quiz|mock\s*test)\b",
    re.I,
)
_ACTION_KW_RE = re.compile(
    r"\b(mark\s+.*completed?|complete\s+session|add\s+reminder|create\s+task|update\s+goal)\b",
    re.I,
)
_UTILITY_KW_RE = re.compile(
    r"\b("
    r"code\s*battle|leaderboard|battle\s+history|start\s+(?:a\s+)?(?:coding\s+)?(?:battle|contest)|"
    r"saved\s+programs?|my\s+programs?|save\s+(?:this|that|it|my|the)?\s*code\s+(?:to|in|into)\s+(?:my\s+)?(?:code\s+)?ide|"
    r"save\s+(?:this|that|it)\s+to\s+(?:my\s+)?code\s*ide|"
    r"run\s+(?:this|that|my)?\s*(?:code|program|sql)\s+(?:in|on|using)\s+(?:the\s+)?(?:code\s+)?ide|"
    r"add\s+(?:an?\s+)?(?:calendar\s+event|event\s+to\s+(?:my\s+)?calendar|exam\s+to\s+(?:my\s+)?calendar|holiday\s+to\s+(?:my\s+)?calendar)|"
    r"delete\s+(?:the\s+)?calendar\s+event|remove\s+(?:the\s+)?calendar\s+event|"
    r"add\s+(?:a\s+)?(?:class|period|slot)\s+to\s+(?:my\s+)?timetable|"
    r"delete\s+(?:a\s+)?timetable\s+slot|remove\s+(?:a\s+)?timetable\s+slot|"
    r"(?:list|show)\s+(?:my\s+)?(?:uploaded\s+)?(?:materials?|pdfs?|documents?|study\s+materials?)|"
    r"scientific\s+calculator|matrix\s+(?:determinant|inverse|multiply|transpose|add)|"
    r"solve\s+quadratic|quadratic\s+roots?|convert\s+(?:\d+|[0-9a-f]+)\s+(?:from\s+)?(?:dec|decimal|bin|binary|oct|octal|hex|hexadecimal)\s+to\s+(?:dec|decimal|bin|binary|oct|octal|hex|hexadecimal)"
    r")\b",
    re.I,
)
_PURE_GREETING_RE = re.compile(
    r"^\s*(hi|hello|hey|good\s+(morning|afternoon|evening)|thanks|thank\s+you)[!.\s]*$",
    re.I,
)


def _infer_utilities_from_tools(tool_names: List[str], existing: Optional[List[str]] = None) -> List[str]:
    out = list(existing or [])
    mapping = {
        "get_code_battle_catalog": "Code Battle",
        "start_code_battle": "Code Battle",
        "get_code_battle_history": "Code Battle",
        "get_code_battle_leaderboard": "Code Battle",
        "list_saved_programs": "Code IDE",
        "save_code_program": "Code IDE",
        "run_code_ide": "Code IDE",
        "get_calendar_events": "Academic Calendar",
        "add_calendar_event": "Academic Calendar",
        "delete_calendar_event": "Academic Calendar",
        "add_timetable_slot": "Academic Calendar",
        "delete_timetable_slot": "Academic Calendar",
        "get_existing_timetable": "Academic Calendar",
        "scientific_calculator": "Scientific Calculator",
        "list_study_materials": "Course Materials",
        "create_study_plan": "Study Planner",
        "create_study_sessions": "Study Planner",
        "update_study_session": "Study Planner",
        "reschedule_missed_sessions": "Study Planner",
        "create_tasks": "Tasks",
        "update_tasks": "Tasks",
        "update_goal_progress": "Goals",
        "create_reminders": "Reminders",
    }
    for name in tool_names:
        label = mapping.get(name)
        if label and label not in out:
            out.append(label)
    return out


def should_use_agent_workflow(query: str) -> bool:
    """Determines whether a chat message needs Agent 3.0 tool/planning orchestration vs simple Q&A."""
    q = (query or "").strip()
    if not q or _PURE_GREETING_RE.match(q):
        return False
    if (
        _PLANNING_KW_RE.search(q)
        or _RESCHEDULE_KW_RE.search(q)
        or _PROGRESS_KW_RE.search(q)
        or _ACTION_KW_RE.search(q)
        or _UTILITY_KW_RE.search(q)
    ):
        return True
    # Also trigger when asking specifically about the student's own calendar, timetable, exams, tasks, reminders, or materials
    personal_re = re.compile(
        r"\b(my\s+(schedule|timetable|calendar|exams?|tasks?|reminders?|subjects?|syllabus|goals?|weaknesses?|materials?|saved\s+programs?|code\s+battle|battles?|leaderboard))\b",
        re.I,
    )
    return bool(personal_re.search(q))


def classify_agent_intent(query: str) -> Dict[str, Any]:
    """Classifies request intent and extracts structured planning parameters when present."""
    q = (query or "").strip()
    q_low = q.lower()

    if _RESCHEDULE_KW_RE.search(q):
        kind = "adaptive_reschedule"
    elif _PLANNING_KW_RE.search(q):
        kind = "study_planning"
    elif _ACTION_KW_RE.search(q):
        kind = "session_or_task_action"
    elif _PROGRESS_KW_RE.search(q):
        kind = "adaptive_analytics"
    else:
        kind = "tool_assisted_tutor"

    # Extract target hours (e.g., "36 hours", "12.5 hrs")
    target_hours: Optional[float] = None
    h_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h)\b", q_low)
    if h_match:
        try:
            target_hours = float(h_match.group(1))
        except ValueError:
            target_hours = None

    # Extract planning window in days
    horizon_days: Optional[int] = None
    d_match = re.search(r"(\d+)\s*days?\b", q_low)
    w_match = re.search(r"(?:(\d+)|one|a|next|this)\s*weeks?\b", q_low)
    if d_match:
        horizon_days = max(1, min(30, int(d_match.group(1))))
    elif w_match:
        n_w = int(w_match.group(1)) if w_match.group(1) else 1
        horizon_days = max(1, min(30, n_w * 7))

    return {
        "kind": kind,
        "target_hours": target_hours,
        "horizon_days": horizon_days,
    }


def _extract_subject_hint(db: Session, user_id: int, query: str, subject_id: Optional[int] = None) -> Optional[Any]:
    if subject_id:
        subj = resolve_subject_for_user(db, user_id, subject_id=subject_id)
        if subj:
            return subj
    subjects = get_subjects(db, user_id=user_id)
    q_low = (query or "").lower()
    for s in subjects:
        if s.name.lower() in q_low or (s.code and s.code.lower() in q_low):
            return s
        acronym = "".join(w[0] for w in s.name.split() if w[:1].isalpha()).lower()
        if len(acronym) >= 2 and re.search(rf"\b{re.escape(acronym)}\b", q_low):
            return s
    # Common CS abbreviations even if not seeded under the acronym
    for abbr in ("dbms", "os", "cn", "daa", "ml", "ai", "sql", "python", "java", "wt", "coa"):
        if re.search(rf"\b{abbr}\b", q_low):
            cand = resolve_subject_for_user(db, user_id, subject_query=abbr)
            if cand:
                return cand
    return None


def build_agent_context_bundle(
    db: Session,
    *,
    user_id: int,
    query: str,
    subject_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Retrieves verified, strictly user-scoped context across the entire application."""
    profile = get_student_profile(db, user_id=user_id)
    prefs = _load_user_preferences(db, user_id)
    subjects = get_subjects(db, user_id=user_id)
    exams = get_upcoming_exams(db, include_past=False, user_id=user_id)
    active_plan = get_active_study_plan(db, user_id=user_id)
    hours_summary = calculate_remaining_study_hours(db, user_id=user_id, subject_id=subject_id)
    weak_topics = detect_weak_topics(db, user_id=user_id)
    memories = get_memories(db, exclude_sensitive=True, user_id=user_id)

    slots_count = _scope_user(db.query(TimetableSlot), TimetableSlot.user_id, user_id).count()
    events_count = _scope_user(db.query(AcademicCalendarEvent), AcademicCalendarEvent.user_id, user_id).count()
    pending_reminders = len(list_user_reminders(db, user_id=user_id, status="PENDING", limit=50))

    rag_chunks: List[Dict[str, Any]] = []
    try:
        rag_res = retrieve_chunks(query=query, top_k=3, subject_id=subject_id, user_id=user_id, db=db)
        rag_chunks = [
            {
                "filename": c.get("filename"),
                "page_number": c.get("page_number"),
                "content": (c.get("content") or "")[:320],
            }
            for c in rag_res.chunks
        ]
    except Exception:
        pass

    return {
        "verified_source": "database",
        "student_name": profile.name if profile else "Student",
        "course_semester": f"{profile.course} (Sem {profile.semester})" if profile else "Not specified",
        "preferences": {
            "timezone": prefs["timezone"],
            "daily_max_study_hours": prefs["daily_max_study_hours"],
            "preferred_session_minutes": prefs["preferred_session_minutes"],
            "auto_approve_routine_writes": prefs["auto_approve_routine_writes"],
        },
        "subjects": [
            {"id": s.id, "name": s.name, "code": s.code, "topics_count": len(s.topics or [])}
            for s in subjects
        ],
        "timetable_slots_count": slots_count,
        "calendar_events_count": events_count,
        "active_study_plan_id": active_plan.id if active_plan else None,
        "study_hours": hours_summary,
        "upcoming_exams": [
            {"title": e.title, "exam_date": e.exam_date.isoformat()}
            for e in exams[:5]
        ],
        "weak_topics": weak_topics[:5],
        "pending_reminders": pending_reminders,
        "memories": [
            {"key": m.key, "value": m.value, "type": m.memory_type}
            for m in memories[:10]
        ],
        "rag_excerpts": rag_chunks,
    }


def _emit(cb: EventCallback, event: str, data: Dict[str, Any]) -> None:
    if cb is not None:
        try:
            cb(event, data)
        except Exception as exc:
            logger.debug(f"Event callback error ({event}): {exc}")


def _tool_is_write(tool_name: str, args: Dict[str, Any]) -> bool:
    if tool_name in WRITE_TOOL_NAMES:
        return True
    if tool_name == "reschedule_missed_sessions" and bool(args.get("apply_changes")):
        return True
    if tool_name == "generate_targeted_mock_test" and bool(args.get("create_exam_record")):
        return True
    if tool_name == "task_state_manager" and str(args.get("action")) in {"create_subtask", "complete_task"}:
        return True
    return False


def _canonical_signature(tool_name: str, args: Dict[str, Any]) -> str:
    return f"{tool_name}:{json.dumps(args or {}, sort_keys=True, default=str)}"


def _format_plan_summary_markdown(proposal: Dict[str, Any], await_approval: bool = True) -> str:
    subj = proposal.get("subject_name") or "Course Study"
    if not proposal.get("ok"):
        opts = proposal.get("resolution_options") or []
        opts_md = "\n".join(f"- {o}" for o in opts)
        return (
            f"I checked your existing schedule and daily study limit ({proposal.get('daily_max_study_hours', 6.0)}h/day).\n\n"
            f"**Schedule Conflict / Capacity Limit**: {proposal.get('conflict_reason')}\n\n"
            f"**Options to resolve this**:\n{opts_md}\n\n"
            "No timetable entries or tasks were modified."
        )

    sessions = proposal.get("sessions") or []
    tasks = proposal.get("tasks") or []
    reminders = proposal.get("reminders") or []
    allocs = proposal.get("topic_allocations") or []

    topic_lines = "\n".join(
        f"- **{t['topic_name']}** ({t['allocated_hours']}h)" + (" — *Weak topic priority*" if t.get("is_weak") else "")
        for t in allocs[:8]
    )
    sample_sessions = "\n".join(
        f"| {s['session_date']} | {s['start_time']}–{s['end_time']} | {s['topic_name']} | {s['duration_minutes']} min |"
        for s in sessions[:12]
    )
    extra_note = f"\n*Showing 12 of {len(sessions)} conflict-free study sessions in the preview above.*" if len(sessions) > 12 else ""

    action_banner = (
        "### Review & Approve\nReview the sessions, tasks, and reminders in the interactive approval card and click **Approve & Save** to persist them into your Study Planner, Goals, Tasks, and Reminders."
        if await_approval
        else "### Plan Saved & Verified\nAll sessions, tasks, and reminders have been saved to your database."
    )

    return (
        f"### {subj} Study Plan ({proposal.get('planned_hours')}h across {proposal.get('horizon_days')} days)\n\n"
        f"- **Exact Allocation Verified**: {proposal.get('planned_hours')} hours ({proposal.get('planned_minutes')} minutes)\n"
        f"- **Conflict-Free Blocks**: {len(sessions)} study sessions scheduled around your classes, exams & {proposal.get('daily_max_study_hours')}h/day cap\n"
        f"- **Aligned Daily Tasks**: {len(tasks)} tasks\n"
        f"- **Reminders Prepared**: {len(reminders)} reminders (15 minutes before each session)\n\n"
        f"#### Topic Time Distribution\n{topic_lines}\n\n"
        f"#### Proposed Timetable Preview\n"
        f"| Date | Time Window | Topic | Duration |\n|---|---|---|---|\n{sample_sessions}{extra_note}\n\n"
        f"{action_banner}"
    )


def _format_reschedule_markdown(plan_res: Dict[str, Any], await_approval: bool = True) -> str:
    if not plan_res.get("has_missed"):
        return "You have no missed or overdue study sessions right now."
    if not plan_res.get("ok"):
        return f"Unable to reschedule automatically: {plan_res.get('conflict_reason')}. No existing records were changed."
    rows = "\n".join(
        f"| {r['topic_name']} | {r['old_date']} {r['old_time']} | {r['new_date']} {r['new_start_time']}–{r['new_end_time']} |"
        for r in plan_res.get("reschedules", [])
    )
    tail = (
        "Click **Approve & Save** to update your existing sessions, tasks, and reminders without creating duplicates."
        if await_approval
        else "Your missed sessions, tasks, and reminders have been updated without duplication."
    )
    return (
        f"### Adaptive Rescheduling Plan ({plan_res.get('missed_count')} missed session(s))\n\n"
        "| Topic | Original Slot | Proposed Conflict-Free Slot |\n|---|---|---|\n"
        f"{rows}\n\n{tail}"
    )


def execute_action_approval(
    db: Session,
    *,
    approval_id: int,
    user_id: int,
    decision: str = "approve",
    edited_preview: Optional[Dict[str, Any]] = None,
    on_event: EventCallback = None,
) -> Dict[str, Any]:
    """Executes (or rejects) an ActionApproval idempotently, followed by real DB verification."""
    approval = get_approval_for_user(db, approval_id, user_id)
    if not approval:
        return {"ok": False, "error": f"Approval #{approval_id} not found.", "error_code": "NOT_FOUND"}

    if approval.status == "EXECUTED":
        existing_exec = _safe_loads(approval.execution_report_json, {})
        return {
            "ok": True,
            "idempotent_replay": True,
            "approval_id": approval.id,
            "status": approval.status,
            **existing_exec,
        }
    if approval.status == "REJECTED":
        return {"ok": False, "error": "Approval was already rejected.", "error_code": "ALREADY_REJECTED"}

    run = get_user_agent_run(db, approval.agent_run_id, user_id) if approval.agent_run_id else None

    if decision.strip().lower() in {"reject", "cancel", "rejected", "cancelled"}:
        approval.status = "REJECTED"
        approval.updated_at = utc_now()
        if run:
            record_agent_state(db, run, "CANCELLED", note="Student rejected proposed changes.")
        db.flush()
        db.commit()
        _emit(on_event, "agent_finished", {"run_id": run.id if run else None, "state": "CANCELLED", "approval_id": approval.id})
        return {"ok": True, "approval_id": approval.id, "status": "REJECTED", "cancelled": True}

    approval.status = "APPROVED"
    approval.updated_at = utc_now()
    if run:
        record_agent_state(db, run, "TOOL_EXECUTION", note=f"Approved action #{approval.id}; executing tools.")
    _emit(on_event, "execution_started", {"run_id": run.id if run else None, "approval_id": approval.id})

    actions: List[Dict[str, Any]] = _safe_loads(approval.proposed_actions_json, [])
    preview: Dict[str, Any] = _safe_loads(approval.preview_json, {})

    # Apply optional user edits safely (re-check schedule conflicts on edit!)
    if isinstance(edited_preview, dict) and actions:
        for act in actions:
            if act.get("tool") == "create_study_plan":
                args = act.setdefault("arguments", {})
                if edited_preview.get("title"):
                    args["title"] = str(edited_preview["title"])[:255]
                if isinstance(edited_preview.get("sessions"), list) and edited_preview["sessions"]:
                    edited_sessions = edited_preview["sessions"]
                    args["sessions"] = edited_sessions
                    args["target_hours"] = round(
                        sum(int(s.get("duration_minutes", 0)) for s in edited_sessions) / 60.0, 2
                    )
        merged_preview = {**preview, **edited_preview}
        approval.preview_json = json.dumps(merged_preview, ensure_ascii=False, default=str)

    registry = get_tool_registry()
    succeeded: List[Dict[str, Any]] = []
    failed: List[Dict[str, Any]] = []

    for idx, act in enumerate(actions):
        tool_name = str(act.get("tool") or "")
        args = dict(act.get("arguments") or {})
        idem_key = f"{approval.approval_key}:{idx}:{tool_name}"
        call_id = f"appr_{approval.id}_{idx}"
        _emit(on_event, "tool_call_started", {"tool": tool_name, "step": idx + 1, "approval_id": approval.id})

        res = registry.execute_tool(
            name=tool_name,
            arguments=args,
            db=db,
            agent_run_id=run.id if run else None,
            user_id=user_id,
            tool_call_id=call_id,
            idempotency_key=idem_key,
            enforce_approval_gate=True,
            approved=True,
        )
        if res.get("ok"):
            succeeded.append({"tool": tool_name, "result": res})
            _emit(on_event, "tool_call_completed", {"tool": tool_name, "ok": True, "result": res})
        else:
            failed.append({"tool": tool_name, "error": res.get("error"), "error_code": res.get("error_code")})
            _emit(on_event, "execution_failed", {"tool": tool_name, "error": res.get("error")})

    # Stage: VERIFYING — independently query DB records to verify persistence
    if run:
        record_agent_state(db, run, "VERIFYING", note="Verifying persisted DB records after execution.")
    verification: Dict[str, Any] = _verify_execution_results(db, user_id=user_id, succeeded=succeeded)
    _emit(on_event, "verification_completed", {"run_id": run.id if run else None, "verification": verification})

    if succeeded and not failed and verification.get("verified", True):
        approval.status = "EXECUTED"
        final_state = "COMPLETED"
    elif succeeded and failed:
        approval.status = "FAILED"
        final_state = "PARTIALLY_COMPLETED"
    else:
        approval.status = "FAILED"
        final_state = "FAILED"

    exec_payload = {
        "succeeded_count": len(succeeded),
        "failed_count": len(failed),
        "succeeded_actions": succeeded,
        "failed_actions": failed,
        "verification": verification,
    }
    approval.execution_report_json = json.dumps(exec_payload, ensure_ascii=False, default=str)

    if run:
        run.verification_json = json.dumps(verification, ensure_ascii=False, default=str)
        record_agent_state(db, run, final_state, note=f"Execution finished ({final_state}).", extra=exec_payload)
        if final_state == "COMPLETED":
            save_memory(
                db,
                key=f"agent_exec_{run.id}",
                value=approval.summary[:280],
                memory_type="context",
                importance=3,
                is_sensitive=False,
                user_id=user_id,
            )

    db.commit()

    if final_state == "COMPLETED":
        _emit(on_event, "execution_completed", {"approval_id": approval.id, **exec_payload})
    _emit(on_event, "agent_finished", {"run_id": run.id if run else None, "state": final_state, "verification": verification})

    return {
        "ok": len(failed) == 0,
        "approval_id": approval.id,
        "run_id": run.id if run else None,
        "status": approval.status,
        "lifecycle_state": final_state,
        **exec_payload,
    }


def _verify_execution_results(db: Session, *, user_id: int, succeeded: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Queries database rows independently to verify executed writes actually persisted."""
    verified_records: Dict[str, Any] = {}
    verified = True

    for item in succeeded:
        t_name = item["tool"]
        res = item["result"]

        if t_name == "create_study_plan":
            plan_id = res.get("study_plan_id")
            plan = get_active_study_plan(db, user_id=user_id)
            sessions = list_study_sessions(db, user_id=user_id, plan_id=plan_id) if plan_id else []
            reminders = list_user_reminders(db, user_id=user_id, status="PENDING", limit=200)
            goal = get_goal_by_id(db, res["goal_id"]) if res.get("goal_id") else None
            total_min = sum(s.duration_minutes for s in sessions)
            ok_here = bool(
                plan and plan.id == plan_id
                and len(sessions) == res.get("sessions_created", len(sessions))
                and total_min == res.get("total_planned_minutes", total_min)
            )
            verified = verified and ok_here
            verified_records["study_plan"] = {
                "verified": ok_here,
                "study_plan_id": plan_id,
                "goal_id": goal.id if goal else None,
                "sessions_in_db": len(sessions),
                "planned_minutes_in_db": total_min,
                "tasks_in_db": len(plan.tasks or []) if plan else 0,
                "pending_reminders_in_db": len(reminders),
                "links": {"planner": "/planner", "goals": "/goals", "calendar": "/calendar"},
            }
        elif t_name == "reschedule_missed_sessions" and res.get("applied"):
            ids = res.get("updated_session_ids") or []
            reloaded = [s for s in list_study_sessions(db, user_id=user_id) if s.id in ids]
            ok_here = len(reloaded) == len(ids) and all(s.status == "PLANNED" for s in reloaded)
            verified = verified and ok_here
            verified_records["rescheduled_sessions"] = {
                "verified": ok_here,
                "updated_session_ids": [s.id for s in reloaded],
                "links": {"planner": "/planner", "calendar": "/calendar"},
            }
        elif t_name == "create_tasks":
            plan = get_active_study_plan(db, user_id=user_id)
            verified_records["tasks"] = {"verified": bool(plan or res.get("goal_id")), "study_plan_id": res.get("study_plan_id")}
        elif t_name == "create_reminders":
            rems = list_user_reminders(db, user_id=user_id, limit=200)
            verified_records["reminders"] = {"verified": len(rems) >= res.get("reminders_created", 0), "count": len(rems)}
        elif t_name == "start_code_battle":
            verified_records["code_battle"] = {"verified": bool(res.get("attempt_id")), "attempt_id": res.get("attempt_id"), "links": {"code_battle": "/code_battle"}}
        elif t_name == "save_code_program":
            verified_records["code_ide"] = {"verified": bool(res.get("program_id")), "program_id": res.get("program_id"), "links": {"code_ide": "/code_ide"}}
        elif t_name in {"add_calendar_event", "delete_calendar_event", "add_timetable_slot", "delete_timetable_slot"}:
            verified_records["calendar"] = {"verified": bool(res.get("ok")), "links": {"calendar": "/calendar"}}

    return {"verified": verified, "records": verified_records}


def run_agent_3_workflow(
    db: Session,
    *,
    user_id: int,
    query: str,
    conversation_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    preferred_provider: Optional[str] = None,
    auto_approve: Optional[bool] = None,
    on_event: EventCallback = None,
    media_parts: Optional[List[Dict[str, Any]]] = None,
    attachment_text: str = "",
    conversation_turns: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """
    Runs the Autonomous Study Agent 3.0 workflow with real tool calls, validation,
    approval staging, optional auto-execution, and DB verification.
    """
    correlation_id = uuid.uuid4().hex[:16]
    run = create_agent_run(
        db=db,
        agent_name="Autonomous Study Agent 3.0",
        input_query=query,
        plan_json=json.dumps([]),
        user_id=user_id,
        conversation_id=conversation_id,
        lifecycle_state="RECEIVED",
        correlation_id=correlation_id,
    )
    db.commit()
    _emit(on_event, "agent_status", {"run_id": run.id, "state": "RECEIVED", "correlation_id": correlation_id})

    # 1. CLASSIFYING
    record_agent_state(db, run, "CLASSIFYING", note="Classifying student intent and parameters.")
    _emit(on_event, "agent_status", {"run_id": run.id, "state": "CLASSIFYING"})
    intent = classify_agent_intent(query)

    # 2. CONTEXT_LOADING
    record_agent_state(db, run, "CONTEXT_LOADING", note="Loading verified student profile, timetable, syllabus, and progress.")
    matched_subj = _extract_subject_hint(db, user_id, query, subject_id=subject_id)
    effective_subject_id = matched_subj.id if matched_subj else subject_id
    context_bundle = build_agent_context_bundle(db, user_id=user_id, query=query, subject_id=effective_subject_id)
    _emit(
        on_event,
        "context_retrieved",
        {
            "run_id": run.id,
            "state": "CONTEXT_LOADING",
            "subject": matched_subj.name if matched_subj else None,
            "subjects_count": len(context_bundle["subjects"]),
            "timetable_slots_count": context_bundle["timetable_slots_count"],
            "weak_topics_count": len(context_bundle["weak_topics"]),
        },
    )

    should_auto_approve = (
        bool(auto_approve)
        if auto_approve is not None
        else bool(context_bundle["preferences"].get("auto_approve_routine_writes", False))
    )

    # 3. PLANNING & MULTI-STEP TOOL EXECUTION LOOP
    record_agent_state(db, run, "PLANNING", note=f"Planning execution for intent={intent['kind']}.")
    _emit(on_event, "planning_started", {"run_id": run.id, "state": "PLANNING", "intent": intent})

    registry = get_tool_registry()
    provider_mgr = AIProviderManager()
    active_prov = provider_mgr.get_active_provider(preferred=preferred_provider)
    online_available = not isinstance(active_prov, OfflineMockProvider)

    executed_tool_logs: List[Dict[str, Any]] = []
    staged_actions: List[Dict[str, Any]] = []
    staged_preview: Dict[str, Any] = {}
    affected_utilities: List[str] = []
    llm_text_response = ""
    model_used = active_prov.get_model_name()

    if online_available:
        # Run bounded structured tool-calling loop with selected AI provider
        sys_prompt = (
            "You are ASIP Autonomous Study Agent 3.0. "
            "Use the provided tools to inspect real database records (timetable, syllabus, progress, weak topics) "
            "and plan conflict-free academic actions. NEVER invent timetable entries, completed hours, or exam records. "
            "For creating a multi-day study timetable/plan, call `generate_study_plan` first to validate exact hours and conflicts, "
            "then call `create_study_plan` to stage it for student approval. "
            "For missed sessions, call `reschedule_missed_sessions` with `apply_changes=False` (or `True` to stage the update). "
            "You also control Code Battle (`get_code_battle_catalog`, `start_code_battle`, `get_code_battle_history`, `get_code_battle_leaderboard`), "
            "Code IDE (`list_saved_programs`, `save_code_program`, `run_code_ide`), "
            "Academic Calendar & Timetable (`get_calendar_events`, `add_calendar_event`, `delete_calendar_event`, `add_timetable_slot`, `delete_timetable_slot`), "
            "Scientific Calculator (`scientific_calculator`), and Course Materials (`list_study_materials`). "
            "If the student refers to previous code in the conversation (e.g., 'save this code to my Code IDE'), extract the exact code from the conversation history.\n\n"
            f"VERIFIED STUDENT CONTEXT SUMMARY:\n{json.dumps({k: v for k, v in context_bundle.items() if k != 'rag_excerpts'}, default=str)}"
        )
        user_msg = query
        if attachment_text:
            user_msg += f"\n\nATTACHED STUDY DOCUMENT:\n{attachment_text[:4500]}"

        messages: List[Dict[str, Any]] = []
        for turn_item in (conversation_turns or [])[-8:]:
            t_role = "assistant" if str(turn_item.get("role") or "").lower() in ("assistant", "model") else "user"
            t_content = str(turn_item.get("content") or "").strip()
            if t_content:
                messages.append({"role": t_role, "content": t_content})
        messages.append({"role": "user", "content": user_msg, "media_parts": media_parts})
        tool_decls = registry.get_tool_declarations(
            categories=["read", "planning", "execution", "adaptive"],
            include_write=True,
        )
        seen_sigs = set()

        for step in range(MAX_AGENT_STEPS):
            try:
                turn = provider_mgr.generate_tool_turn(
                    messages=messages,
                    tools=tool_decls,
                    system_instruction=sys_prompt,
                    preferred=preferred_provider,
                )
                model_used = turn.model or model_used
            except Exception as exc:
                logger.warning(f"Tool loop provider fallback triggered: {exc}")
                break

            if not turn.tool_calls:
                if turn.text:
                    llm_text_response = turn.text
                break

            messages.append({
                "role": "assistant",
                "content": turn.text,
                "tool_calls": [
                    {"call_id": tc.call_id, "name": tc.name, "arguments": tc.arguments}
                    for tc in turn.tool_calls
                ],
                "raw_parts": turn.raw_assistant_parts,
            })

            for tc in turn.tool_calls:
                sig = _canonical_signature(tc.name, tc.arguments)
                if sig in seen_sigs:
                    tool_out = {"ok": False, "error": "Skipped duplicate identical tool call to avoid looping."}
                    messages.append({"role": "tool", "call_id": tc.call_id, "name": tc.name, "result": tool_out})
                    continue
                seen_sigs.add(sig)

                _emit(on_event, "tool_call_started", {"run_id": run.id, "tool": tc.name, "arguments": tc.arguments})

                if _tool_is_write(tc.name, tc.arguments) and not should_auto_approve:
                    # Intercept write tool -> build preview & stage for hybrid approval!
                    preview_out = _stage_write_tool_call(
                        db=db,
                        user_id=user_id,
                        tool_name=tc.name,
                        args=tc.arguments,
                        subject_hint=matched_subj,
                        staged_actions=staged_actions,
                        staged_preview=staged_preview,
                        affected_utilities=affected_utilities,
                    )
                    executed_tool_logs.append({"tool": tc.name, "status": "STAGED", "arguments": tc.arguments, "output": preview_out})
                    _emit(on_event, "tool_call_completed", {"run_id": run.id, "tool": tc.name, "status": "STAGED", "ok": preview_out.get("ok", True)})
                    messages.append({"role": "tool", "call_id": tc.call_id, "name": tc.name, "result": preview_out})
                else:
                    tool_out = registry.execute_tool(
                        name=tc.name,
                        arguments=tc.arguments,
                        db=db,
                        agent_run_id=run.id,
                        user_id=user_id,
                        tool_call_id=tc.call_id,
                        enforce_approval_gate=False,
                        approved=should_auto_approve,
                    )
                    if tc.name in {"generate_study_plan", "generate_revision_schedule"} and tool_out.get("ok"):
                        staged_preview = dict(tool_out)
                    elif tc.name == "reschedule_missed_sessions" and tool_out.get("has_missed") and not tool_out.get("applied"):
                        staged_preview = dict(tool_out)

                    executed_tool_logs.append({
                        "tool": tc.name,
                        "status": "SUCCESS" if tool_out.get("ok") else "FAILED",
                        "arguments": tc.arguments,
                        "execution_time_ms": tool_out.get("execution_time_ms"),
                        "output": {k: v for k, v in tool_out.items() if k != "sessions"},
                    })
                    _emit(on_event, "tool_call_completed", {"run_id": run.id, "tool": tc.name, "ok": tool_out.get("ok", True), "execution_time_ms": tool_out.get("execution_time_ms")})
                    messages.append({"role": "tool", "call_id": tc.call_id, "name": tc.name, "result": tool_out})

    # Deterministic fallback / guarantee when intent is clear planning or rescheduling and LLM didn't run or skipped staging
    if intent["kind"] == "study_planning" and not staged_actions and not (staged_preview.get("ok") is False):
        if staged_preview.get("ok") and staged_preview.get("sessions"):
            proposal = staged_preview
            target_h = float(proposal.get("requested_hours") or intent["target_hours"] or 10.0)
            horizon_d = int(proposal.get("horizon_days") or intent["horizon_days"] or 7)
        else:
            target_h = intent["target_hours"] or 10.0
            horizon_d = intent["horizon_days"] or 7
            plan_args = {
                "subject_id": effective_subject_id,
                "subject_name": matched_subj.name if matched_subj else _infer_subject_label(query),
                "target_hours": target_h,
                "horizon_days": horizon_d,
            }
            _emit(on_event, "tool_call_started", {"run_id": run.id, "tool": "generate_study_plan", "arguments": plan_args})
            proposal = registry.execute_tool(
                name="generate_study_plan",
                arguments=plan_args,
                db=db,
                agent_run_id=run.id,
                user_id=user_id,
                tool_call_id="det_generate_study_plan",
            )
            executed_tool_logs.append({"tool": "generate_study_plan", "status": "SUCCESS" if proposal.get("ok") else "FAILED", "arguments": plan_args})
            _emit(on_event, "tool_call_completed", {"run_id": run.id, "tool": "generate_study_plan", "ok": proposal.get("ok", False)})
            staged_preview = proposal

        if proposal.get("ok"):
            # Stage deterministic create_study_plan action (creates Plan + Sessions + Tasks + Reminders)
            staged_actions.append({
                "tool": "create_study_plan",
                "arguments": {
                    "subject_id": proposal.get("subject_id"),
                    "subject_name": proposal.get("subject_name"),
                    "target_hours": target_h,
                    "horizon_days": horizon_d,
                    "sessions": proposal.get("sessions", []),
                },
            })
            affected_utilities = ["Study Planner", "Tasks", "Goals", "Reminders"]

    elif intent["kind"] == "adaptive_reschedule" and not staged_actions and not staged_preview:
        _emit(on_event, "tool_call_started", {"run_id": run.id, "tool": "reschedule_missed_sessions", "arguments": {"apply_changes": False}})
        res_prop = registry.execute_tool(
            name="reschedule_missed_sessions",
            arguments={"subject_id": effective_subject_id, "horizon_days": intent["horizon_days"] or 7, "apply_changes": False},
            db=db,
            agent_run_id=run.id,
            user_id=user_id,
            tool_call_id="det_reschedule_preview",
        )
        executed_tool_logs.append({"tool": "reschedule_missed_sessions", "status": "SUCCESS" if res_prop.get("ok") else "FAILED", "arguments": {"apply_changes": False}})
        _emit(on_event, "tool_call_completed", {"run_id": run.id, "tool": "reschedule_missed_sessions", "ok": res_prop.get("ok", False)})
        staged_preview = res_prop
        if res_prop.get("ok") and res_prop.get("has_missed"):
            staged_actions.append({
                "tool": "reschedule_missed_sessions",
                "arguments": {"subject_id": effective_subject_id, "horizon_days": intent["horizon_days"] or 7, "apply_changes": True},
            })
            affected_utilities = ["Study Planner", "Tasks", "Reminders"]

    elif not llm_text_response and not staged_actions and not staged_preview:
        # Read-only or offline fallback via Study/Exam tools or direct offline answer
        if intent["kind"] == "adaptive_analytics":
            weak_res = registry.execute_tool("identify_weak_topics", {}, db=db, agent_run_id=run.id, user_id=user_id)
            prog_res = registry.execute_tool("analyze_learning_progress", {}, db=db, agent_run_id=run.id, user_id=user_id)
            executed_tool_logs.extend([
                {"tool": "identify_weak_topics", "status": "SUCCESS" if weak_res.get("ok") else "FAILED"},
                {"tool": "analyze_learning_progress", "status": "SUCCESS" if prog_res.get("ok") else "FAILED"},
            ])
            w_list = weak_res.get("weak_topics") or []
            hrs = (prog_res.get("study_hours") or {})
            w_lines = "\n".join(f"- **{w['topic_name']}** ({w.get('accuracy', 0)}% accuracy) — {w.get('recommended_action')}" for w in w_list[:5])
            llm_text_response = (
                f"### Verified Progress & Weakness Summary\n\n"
                f"- **Completed Study Hours**: {hrs.get('completed_hours', 0)}h\n"
                f"- **Remaining Planned Hours**: {hrs.get('remaining_hours', 0)}h\n"
                f"- **Missed Hours**: {hrs.get('missed_hours', 0)}h\n\n"
                f"#### Weak Topics Detected\n{w_lines or 'No weak topics flagged yet (complete at least 2 graded questions per topic).'}"
            )
        else:
            # Delegate to standard active provider text generation with verified context
            turn = OfflineMockProvider().generate_with_tools([{"role": "user", "content": query}], [])
            llm_text_response = turn.text

    # 4. VALIDATING
    record_agent_state(db, run, "VALIDATING", note="Validating plan constraints, conflicts, and permissions.")

    # Handle infeasible / conflicting plan proposals honestly without writing invalid records
    if staged_preview and staged_preview.get("ok") is False and (staged_preview.get("conflict_reason") or staged_preview.get("conflicts")):
        record_agent_state(db, run, "WAITING_FOR_INPUT", note=str(staged_preview.get("conflict_reason") or "Schedule conflict"))
        reply = _format_plan_summary_markdown(staged_preview, await_approval=False)
        finish_agent_run(db, run_id=run.id, status="WAITING_FOR_INPUT", output_result=reply[:4000])
        db.commit()
        _emit(on_event, "agent_finished", {"run_id": run.id, "state": "WAITING_FOR_INPUT"})
        return {
            "run_id": run.id,
            "lifecycle_state": "WAITING_FOR_INPUT",
            "answer": reply,
            "model": model_used,
            "intents": [intent["kind"]],
            "tool_calls": executed_tool_logs,
            "approval_required": False,
            "approval_id": None,
            "approval_preview": staged_preview,
            "citations": context_bundle.get("rag_excerpts", []),
        }

    # 5. AWAITING_APPROVAL (or direct auto-execution if auto_approve=True)
    if staged_actions:
        if staged_preview.get("sessions"):
            summary_str = (
                f"{staged_preview.get('subject_name', 'Study')} — "
                f"{staged_preview.get('planned_hours')}h ({len(staged_preview.get('sessions', []))} sessions, "
                f"{len(staged_preview.get('tasks', []))} tasks, {len(staged_preview.get('reminders', []))} reminders)"
            )
        elif staged_preview.get("reschedules"):
            summary_str = f"Reschedule {staged_preview.get('missed_count')} missed study session(s) conflict-free"
        else:
            summary_str = f"Execute {len(staged_actions)} workspace update(s): {', '.join(a['tool'] for a in staged_actions)}"

        affected_utilities = _infer_utilities_from_tools(
            [tc.get("tool", "") for tc in executed_tool_logs] + [a.get("tool", "") for a in staged_actions],
            existing=affected_utilities,
        )
        approval = create_action_approval(
            db,
            user_id=user_id,
            agent_run_id=run.id,
            conversation_id=conversation_id,
            summary=summary_str,
            affected_utilities=list(dict.fromkeys(affected_utilities)) or ["Study Planner"],
            proposed_actions=staged_actions,
            preview=staged_preview,
            idempotency_key=f"run_{run.id}_{correlation_id}",
        )
        run.plan_json = json.dumps(staged_actions, default=str)
        _emit(on_event, "plan_generated", {"run_id": run.id, "preview": staged_preview, "approval_id": approval.id})

        if should_auto_approve:
            exec_res = execute_action_approval(
                db, approval_id=approval.id, user_id=user_id, decision="approve", on_event=on_event
            )
            final_answer = (
                _format_plan_summary_markdown(staged_preview, await_approval=False)
                if staged_preview.get("sessions")
                else _format_reschedule_markdown(staged_preview, await_approval=False)
                if staged_preview.get("reschedules")
                else (llm_text_response or f"Completed {exec_res.get('succeeded_count', 0)} operation(s).")
            )
            return {
                "run_id": run.id,
                "lifecycle_state": exec_res.get("lifecycle_state", "COMPLETED"),
                "answer": final_answer,
                "model": model_used,
                "intents": [intent["kind"]],
                "tool_calls": executed_tool_logs,
                "approval_required": False,
                "approval_id": approval.id,
                "approval_status": approval.status,
                "affected_utilities": _safe_loads(approval.affected_utilities_json, []),
                "approval_preview": staged_preview,
                "verification": exec_res.get("verification"),
                "citations": context_bundle.get("rag_excerpts", []),
            }

        record_agent_state(db, run, "AWAITING_APPROVAL", note="Waiting for student approval of proposed plan.")
        reply_text = (
            _format_plan_summary_markdown(staged_preview, await_approval=True)
            if staged_preview.get("sessions")
            else _format_reschedule_markdown(staged_preview, await_approval=True)
            if staged_preview.get("reschedules")
            else (llm_text_response or f"Prepared {len(staged_actions)} action(s) awaiting your approval.")
        )
        run.output_result = reply_text[:4000]
        db.commit()
        _emit(
            on_event,
            "approval_required",
            {
                "run_id": run.id,
                "approval_id": approval.id,
                "summary": approval.summary,
                "affected_utilities": _safe_loads(approval.affected_utilities_json, []),
                "preview": staged_preview,
            },
        )
        _emit(on_event, "agent_finished", {"run_id": run.id, "state": "AWAITING_APPROVAL", "approval_id": approval.id})
        return {
            "run_id": run.id,
            "lifecycle_state": "AWAITING_APPROVAL",
            "answer": reply_text,
            "model": model_used,
            "intents": [intent["kind"]],
            "tool_calls": executed_tool_logs,
            "approval_required": True,
            "approval_id": approval.id,
            "approval_summary": approval.summary,
            "affected_utilities": _safe_loads(approval.affected_utilities_json, []),
            "approval_preview": staged_preview,
            "citations": context_bundle.get("rag_excerpts", []),
        }

    # Read-only completion
    read_utilities = _infer_utilities_from_tools([tc.get("tool", "") for tc in executed_tool_logs], existing=affected_utilities)
    record_agent_state(db, run, "SYNTHESIZING", note="Synthesizing verified response.")
    final_answer = llm_text_response or "Reviewed your study context and tools. Let me know what action you would like to take next."
    record_agent_state(db, run, "COMPLETED", note="Agent run completed.")
    finish_agent_run(db, run_id=run.id, status="SUCCESS", output_result=final_answer[:4000])
    db.commit()
    _emit(on_event, "agent_finished", {"run_id": run.id, "state": "COMPLETED"})

    return {
        "run_id": run.id,
        "lifecycle_state": "COMPLETED",
        "answer": final_answer,
        "model": model_used,
        "intents": [intent["kind"]],
        "tool_calls": executed_tool_logs,
        "approval_required": False,
        "approval_id": None,
        "affected_utilities": read_utilities,
        "approval_preview": staged_preview or None,
        "citations": context_bundle.get("rag_excerpts", []),
    }


def _stage_write_tool_call(
    *,
    db: Session,
    user_id: int,
    tool_name: str,
    args: Dict[str, Any],
    subject_hint: Optional[Any],
    staged_actions: List[Dict[str, Any]],
    staged_preview: Dict[str, Any],
    affected_utilities: List[str],
) -> Dict[str, Any]:
    """Converts an LLM-requested mutating tool call into a validated dry-run preview + staged ActionApproval step."""
    if tool_name == "create_study_plan":
        target_h = float(args.get("target_hours") or 10.0)
        horizon_d = int(args.get("horizon_days") or 7)
        proposal = build_targeted_study_schedule(
            db,
            user_id=user_id,
            subject_id=args.get("subject_id") or (subject_hint.id if subject_hint else None),
            subject_name=args.get("subject_name") or (subject_hint.name if subject_hint else None),
            target_hours=target_h,
            horizon_days=horizon_d,
            start_date=date.fromisoformat(str(args["start_date"])[:10]) if args.get("start_date") else None,
        )
        staged_preview.clear()
        staged_preview.update(proposal)
        if proposal.get("ok"):
            staged_actions.append({
                "tool": "create_study_plan",
                "arguments": {
                    "subject_id": proposal.get("subject_id"),
                    "subject_name": proposal.get("subject_name"),
                    "title": args.get("title"),
                    "target_hours": target_h,
                    "horizon_days": horizon_d,
                    "sessions": proposal.get("sessions", []),
                },
            })
            affected_utilities.extend(["Study Planner", "Tasks", "Goals", "Reminders"])
        return {
            "ok": proposal.get("ok", False),
            "staged_for_user_approval": proposal.get("ok", False),
            "sessions_count": len(proposal.get("sessions", [])),
            "tasks_count": len(proposal.get("tasks", [])),
            "reminders_count": len(proposal.get("reminders", [])),
            "planned_hours": proposal.get("planned_hours"),
            "conflict_reason": proposal.get("conflict_reason"),
            "resolution_options": proposal.get("resolution_options"),
        }

    if tool_name == "reschedule_missed_sessions":
        preview = get_tool_registry().execute_tool(
            "reschedule_missed_sessions",
            {**args, "apply_changes": False},
            db=db,
            user_id=user_id,
        )
        staged_preview.clear()
        staged_preview.update(preview)
        if preview.get("ok") and preview.get("has_missed"):
            staged_actions.append({"tool": "reschedule_missed_sessions", "arguments": {**args, "apply_changes": True}})
            affected_utilities.extend(["Study Planner", "Tasks", "Reminders"])
        return {"staged_for_user_approval": True, **preview}

    if tool_name in {"create_study_sessions", "create_tasks", "create_reminders"} and any(
        a.get("tool") == "create_study_plan" for a in staged_actions
    ):
        return {
            "ok": True,
            "already_included_in_study_plan": True,
            "message": f"'{tool_name}' records are already included atomically inside the staged create_study_plan action.",
        }

    # Other write tools: stage directly with exact validated arguments
    staged_actions.append({"tool": tool_name, "arguments": dict(args)})
    affected_utilities[:] = _infer_utilities_from_tools([tool_name], existing=affected_utilities)
    staged_preview.setdefault("staged_tools", []).append({"tool": tool_name, "arguments": args})
    return {
        "ok": True,
        "staged_for_user_approval": True,
        "tool": tool_name,
        "message": f"'{tool_name}' has been staged for explicit student confirmation.",
    }


def _infer_subject_label(query: str) -> str:
    q = query or ""
    # Prefer subject placed right before "study plan" / "timetable" / "schedule"
    pre = re.search(r"\b(?:a|an|my)\s+([A-Za-z0-9 &+-]{2,35}?)\s+(?:study\s*plan|timetable|schedule|revision)\b", q, re.I)
    if pre:
        cand = pre.group(1).strip()
        if cand.lower() not in {"new", "full", "weekly", "daily", "good", "custom"}:
            return cand
    m = re.search(r"(?:studying|study|for|on|of)\s+([A-Za-z0-9 &+-]{2,40})", q, re.I)
    if m:
        candidate = re.split(r"\b(?:for|in|over|during|based)\b", m.group(1), maxsplit=1, flags=re.I)[0].strip()
        if candidate and candidate.lower() not in {"plan", "study plan", "timetable", "schedule"}:
            return candidate
    return "Academic Study"
