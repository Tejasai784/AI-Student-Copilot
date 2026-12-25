"""Deterministic Study Scheduling, Conflict Detection & Adaptive Rescheduling Engine.

Handles complex planning requests such as:
  "Create a timetable for studying DBMS for 36 hours in one week."

Rules enforced deterministically in Python (never guessed by the LLM):
  - Intersects daily waking windows against TimetableSlot (classes/labs/breaks),
    AcademicCalendarEvent (holidays, exams, classwork), and existing PLANNED StudySessions.
  - Respects configured student timezone and daily_max_study_hours cap unless explicitly
    confirmed/overridden.
  - Inserts mandatory breaks between study blocks (no back-to-back sessions > 90 min without
    a 15+ min break).
  - Distributes time across prioritized syllabus topics (weak topics & incomplete units first).
  - Validates exact sum(duration_minutes) == target_minutes when feasible, OR returns an
    explicit conflict & capacity report without writing invalid schedules to the DB.
  - Supports adaptive missed-session analysis and conflict-free rescheduling by updating
    existing records rather than creating duplicates.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy import or_
from sqlalchemy.orm import Session

from database.academic_crud import get_student_settings, get_upcoming_exams
from database.agent_crud import (
    _scope_user,
    list_study_sessions,
    update_study_session_record,
)
from database.crud import get_subjects
from database.models import (
    AcademicCalendarEvent,
    Reminder,
    StudyPlan,
    StudySession,
    StudyTask,
    Subject,
    SyllabusTopic,
    TimetableSlot,
)
from services.analytics_service import detect_weak_topics

DEFAULT_WAKING_START_MIN = 6 * 60 + 30    # 06:30 local
DEFAULT_WAKING_END_MIN = 22 * 60 + 30     # 22:30 local
HOLIDAY_WAKING_START_MIN = 8 * 60         # 08:00 local
HOLIDAY_WAKING_END_MIN = 22 * 60          # 22:00 local
MIN_BUFFER_MINUTES = 15                   # Break / transition gap between adjacent blocks
MAX_BLOCK_MINUTES = 90
MIN_BLOCK_MINUTES = 30

WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _hhmm_to_min(hhmm: str) -> int:
    try:
        h, m = map(int, str(hhmm).strip().split(":")[:2])
        return max(0, min(24 * 60, h * 60 + m))
    except Exception:
        return 0


def _min_to_hhmm(minutes: int) -> str:
    m = max(0, min(23 * 60 + 59, int(minutes)))
    return f"{m // 60:02d}:{m % 60:02d}"


def _now_in_tz(tz_name: str) -> datetime:
    try:
        return datetime.now(ZoneInfo(tz_name or "Asia/Kolkata"))
    except Exception:
        return datetime.now(timezone.utc)


def _local_to_utc(d: date, hhmm: str, tz_name: str, subtract_minutes: int = 0) -> datetime:
    h, m = map(int, hhmm.split(":"))
    try:
        tz = ZoneInfo(tz_name or "Asia/Kolkata")
    except Exception:
        tz = timezone.utc
    local_dt = datetime.combine(d, time(hour=h, minute=m), tzinfo=tz) - timedelta(minutes=subtract_minutes)
    return local_dt.astimezone(timezone.utc)


def _subtract_intervals(
    base_windows: List[Tuple[int, int]],
    blocked: List[Tuple[int, int]],
    pad: int = 0,
) -> List[Tuple[int, int]]:
    """Subtracts blocked intervals (expanded by `pad` minutes) from base_windows."""
    free = list(base_windows)
    for b_start, b_end in blocked:
        bs = max(0, b_start - pad)
        be = min(24 * 60, b_end + pad)
        if bs >= be:
            continue
        next_free: List[Tuple[int, int]] = []
        for fs, fe in free:
            if be <= fs or bs >= fe:
                next_free.append((fs, fe))
            else:
                if bs > fs:
                    next_free.append((fs, bs))
                if be < fe:
                    next_free.append((be, fe))
        free = next_free
    return [(s, e) for s, e in free if e - s >= MIN_BLOCK_MINUTES]


def _load_user_preferences(db: Session, user_id: int) -> Dict[str, Any]:
    stg = get_student_settings(db, user_id=user_id)
    windows: Optional[List[Tuple[int, int]]] = None
    if stg and getattr(stg, "preferred_study_windows_json", None):
        try:
            raw = json.loads(stg.preferred_study_windows_json)
            if isinstance(raw, list):
                parsed = [
                    (_hhmm_to_min(w["start"]), _hhmm_to_min(w["end"]))
                    for w in raw
                    if isinstance(w, dict) and w.get("start") and w.get("end")
                ]
                if parsed:
                    windows = [(s, e) for s, e in parsed if e > s]
        except Exception:
            windows = None
    return {
        "timezone": (getattr(stg, "timezone", None) or "Asia/Kolkata") if stg else "Asia/Kolkata",
        "daily_max_study_hours": float(getattr(stg, "daily_max_study_hours", 6.0) or 6.0) if stg else 6.0,
        "preferred_session_minutes": int(getattr(stg, "preferred_session_minutes", 60) or 60) if stg else 60,
        "auto_approve_routine_writes": bool(getattr(stg, "auto_approve_routine_writes", False)) if stg else False,
        "preferred_windows": windows,
    }


def resolve_subject_for_user(
    db: Session,
    user_id: int,
    *,
    subject_id: Optional[int] = None,
    subject_query: Optional[str] = None,
) -> Optional[Subject]:
    subjects = get_subjects(db, user_id=user_id)
    if not subjects:
        return None
    if subject_id is not None:
        match = next((s for s in subjects if s.id == subject_id), None)
        if match:
            return match
    q = (subject_query or "").strip().lower()
    if q:
        for s in subjects:
            if s.name.lower() == q or s.code.lower() == q:
                return s
        for s in subjects:
            if q in s.name.lower() or s.name.lower() in q or q in s.code.lower():
                return s
        # Common CS abbreviation aliases (e.g. "DBMS" -> "Database Management Systems")
        aliases = {
            "dbms": ("database management", "dbms", "sql"),
            "os": ("operating system",),
            "cn": ("computer network", "networking"),
            "dsa": ("data structure", "algorithm"),
            "daa": ("design and analysis", "algorithm"),
            "coa": ("computer organization", "computer architecture"),
            "wt": ("web tech", "web technology"),
            "ml": ("machine learning",),
            "ai": ("artificial intelligence",),
            "se": ("software engineering",),
            "toc": ("theory of computation", "automata"),
        }
        for kw in aliases.get(q, ()):
            for s in subjects:
                if kw in s.name.lower() or kw in (s.code or "").lower():
                    return s
        # Initials match (e.g. "OS" matches "Operating Systems")
        q_clean = "".join(ch for ch in q if ch.isalnum())
        for s in subjects:
            initials = "".join(w[0].lower() for w in s.name.split() if w and w[0].isalpha())
            if initials and (initials == q_clean or q_clean in initials):
                return s
    return None


def prioritize_syllabus_topics(
    db: Session,
    user_id: int,
    subject: Optional[Subject],
    subject_hint: str = "General Study",
) -> List[Dict[str, Any]]:
    """Orders subject topics prioritizing weak areas, incomplete syllabus units, then review."""
    weak_list = detect_weak_topics(db, user_id=user_id)
    weak_names = {
        str(w.get("topic_name") or "").strip().lower()
        for w in weak_list
        if subject is None or w.get("subject_id") in {subject.id, 0, None}
    }

    topics_out: List[Dict[str, Any]] = []
    seen = set()
    if subject and subject.topics:
        sorted_topics = sorted(subject.topics, key=lambda t: (t.unit_number, t.id))
        for t in sorted_topics:
            key = t.topic_name.strip().lower()
            if not key or key in seen:
                continue
            seen.add(key)
            is_weak = any(wn in key or key in wn for wn in weak_names if wn)
            weight = 1.5 if is_weak else (1.1 if not t.is_completed else 0.7)
            priority = 1 if is_weak else (2 if not t.is_completed else 4)
            topics_out.append({
                "subject_id": subject.id,
                "unit_number": t.unit_number,
                "topic_name": t.topic_name.strip(),
                "is_completed": bool(t.is_completed),
                "is_weak": is_weak,
                "weight": weight,
                "priority": priority,
            })

    if not topics_out:
        # Fallback when the subject has no granular syllabus topics seeded yet
        label = subject.name if subject else subject_hint
        default_units = [
            (1, f"{label}: Core Architecture & Foundations", 1.2, 2),
            (2, f"{label}: Data Models, Design & Key Algorithms", 1.3, 1),
            (3, f"{label}: Normalization, Optimization & Case Problems", 1.3, 1),
            (4, f"{label}: Applied Problem Solving & Past Paper Practice", 1.2, 2),
            (5, f"{label}: Comprehensive Revision & Timed Self-Test", 1.0, 3),
        ]
        for u, name, w, p in default_units:
            topics_out.append({
                "subject_id": subject.id if subject else None,
                "unit_number": u,
                "topic_name": name,
                "is_completed": False,
                "is_weak": False,
                "weight": w,
                "priority": p,
            })

    # Prioritize urgent / weak topics earlier while preserving unit progression
    topics_out.sort(key=lambda x: (x["priority"], x.get("unit_number") or 99))
    return topics_out


def get_available_study_windows(
    db: Session,
    *,
    user_id: int,
    start_date: Optional[date] = None,
    horizon_days: int = 7,
    daily_max_hours_override: Optional[float] = None,
    exclude_plan_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Computes day-by-day conflict-free study intervals across TimetableSlot, CalendarEvents & StudySessions."""
    prefs = _load_user_preferences(db, user_id)
    tz_name = prefs["timezone"]
    now_local = _now_in_tz(tz_name)
    base_date = start_date or now_local.date()
    horizon_days = max(1, min(int(horizon_days), 30))
    end_date = base_date + timedelta(days=horizon_days - 1)

    daily_cap_hours = (
        float(daily_max_hours_override)
        if daily_max_hours_override is not None
        else prefs["daily_max_study_hours"]
    )
    daily_cap_hours = max(0.5, min(16.0, daily_cap_hours))
    daily_cap_minutes = int(round(daily_cap_hours * 60))

    # 1. Load TimetableSlots (class/lab/tutorial/break)
    slots = _scope_user(db.query(TimetableSlot), TimetableSlot.user_id, user_id).all()
    slots_by_day: Dict[str, List[TimetableSlot]] = {}
    for s in slots:
        slots_by_day.setdefault(s.day_of_week, []).append(s)

    # 2. Load Calendar Events within horizon
    cal_events = (
        _scope_user(db.query(AcademicCalendarEvent), AcademicCalendarEvent.user_id, user_id)
        .filter(
            AcademicCalendarEvent.start_date <= end_date,
            or_(
                AcademicCalendarEvent.end_date.is_(None),
                AcademicCalendarEvent.end_date >= base_date,
            ),
        )
        .all()
    )

    # 3. Load Existing Planned StudySessions within horizon
    existing_sessions = list_study_sessions(
        db,
        user_id=user_id,
        start_date=base_date,
        end_date=end_date,
        status="PLANNED",
    )
    if exclude_plan_id is not None:
        existing_sessions = [s for s in existing_sessions if s.plan_id != exclude_plan_id]

    days_report: List[Dict[str, Any]] = []
    total_available_minutes = 0
    total_blocked_class_minutes = 0
    conflicts_noted: List[str] = []

    for offset in range(horizon_days):
        d = base_date + timedelta(days=offset)
        day_name = WEEKDAY_NAMES[d.weekday()]
        day_events = [
            ev
            for ev in cal_events
            if ev.start_date <= d <= (ev.end_date or ev.start_date)
        ]
        is_holiday = any(ev.event_type == "HOLIDAY" for ev in day_events)
        has_exam = any(ev.event_type == "EXAM" for ev in day_events)

        if prefs["preferred_windows"]:
            base_windows = list(prefs["preferred_windows"])
        elif is_holiday or day_name == "Sunday":
            base_windows = [(HOLIDAY_WAKING_START_MIN, HOLIDAY_WAKING_END_MIN)]
        else:
            base_windows = [(DEFAULT_WAKING_START_MIN, DEFAULT_WAKING_END_MIN)]

        # If planning for today in local time, do not schedule sessions in the past
        if d == now_local.date():
            min_now = now_local.hour * 60 + now_local.minute + 15
            base_windows = [
                (max(s, min_now), e) for s, e in base_windows if e - max(s, min_now) >= MIN_BLOCK_MINUTES
            ]

        blocked: List[Tuple[int, int]] = []
        day_class_minutes = 0
        if not is_holiday:
            for sl in slots_by_day.get(day_name, []):
                bs = _hhmm_to_min(sl.start_time)
                be = _hhmm_to_min(sl.end_time)
                if be > bs:
                    blocked.append((bs, be))
                    day_class_minutes += be - bs

        if has_exam:
            # Reserve daytime college exam hours (09:00-13:00) cleanly
            blocked.append((9 * 60, 13 * 60))
            exam_titles = [ev.title for ev in day_events if ev.event_type == "EXAM"]
            conflicts_noted.append(f"{d.isoformat()}: Exam scheduled ({', '.join(exam_titles)})")

        existing_day_minutes = 0
        for ex in existing_sessions:
            if ex.session_date == d:
                es = _hhmm_to_min(ex.start_time)
                ee = _hhmm_to_min(ex.end_time)
                if ee > es:
                    blocked.append((es, ee))
                    existing_day_minutes += ee - es

        free_intervals = _subtract_intervals(base_windows, blocked, pad=MIN_BUFFER_MINUTES)

        # Calculate max usable study minutes inside free_intervals accounting for mandatory breaks between blocks
        max_allocatable_today = _max_packable_minutes(free_intervals)
        effective_day_cap = max(0, daily_cap_minutes - existing_day_minutes)
        usable_today = min(max_allocatable_today, effective_day_cap)
        total_available_minutes += usable_today
        total_blocked_class_minutes += day_class_minutes

        days_report.append({
            "date": d.isoformat(),
            "day_of_week": day_name,
            "is_holiday": is_holiday,
            "has_exam": has_exam,
            "blocked_class_minutes": day_class_minutes,
            "existing_planned_study_minutes": existing_day_minutes,
            "daily_cap_minutes": daily_cap_minutes,
            "usable_study_minutes": usable_today,
            "free_windows": [
                {"start": _min_to_hhmm(s), "end": _min_to_hhmm(e), "minutes": e - s}
                for s, e in free_intervals
            ],
            "blocked_intervals": [
                {"start": _min_to_hhmm(s), "end": _min_to_hhmm(e)}
                for s, e in sorted(blocked)
            ],
        })

    return {
        "timezone": tz_name,
        "start_date": base_date.isoformat(),
        "end_date": end_date.isoformat(),
        "horizon_days": horizon_days,
        "daily_max_study_hours": daily_cap_hours,
        "preferred_session_minutes": prefs["preferred_session_minutes"],
        "total_available_minutes": total_available_minutes,
        "total_available_hours": round(total_available_minutes / 60.0, 2),
        "total_blocked_class_hours": round(total_blocked_class_minutes / 60.0, 2),
        "conflicts_noted": conflicts_noted,
        "days": days_report,
    }


def _max_packable_minutes(free_intervals: List[Tuple[int, int]]) -> int:
    """Maximum minutes packable into free_intervals respecting MAX_BLOCK_MINUTES + MIN_BUFFER_MINUTES gaps."""
    total = 0
    for fs, fe in free_intervals:
        cur = fs
        while cur + MIN_BLOCK_MINUTES <= fe:
            chunk = min(MAX_BLOCK_MINUTES, fe - cur)
            total += chunk
            cur += chunk + MIN_BUFFER_MINUTES
    return total


def distribute_study_hours(
    topics: List[Dict[str, Any]],
    target_minutes: int,
) -> List[Dict[str, Any]]:
    """Deterministically distributes exact target_minutes across prioritized topics."""
    if not topics or target_minutes <= 0:
        return []
    total_w = sum(max(0.1, float(t.get("weight", 1.0))) for t in topics)
    raw = [target_minutes * (max(0.1, float(t.get("weight", 1.0))) / total_w) for t in topics]
    allocs = [max(MIN_BLOCK_MINUTES if target_minutes >= MIN_BLOCK_MINUTES * len(topics) else 15, int(round(x / 5.0) * 5)) for x in raw]

    # Adjust rounding drift so sum(allocs) == target_minutes exactly
    diff = target_minutes - sum(allocs)
    idx = 0
    while diff != 0 and allocs:
        step = 5 if abs(diff) >= 5 else abs(diff)
        if diff > 0:
            allocs[idx % len(allocs)] += step
            diff -= step
        else:
            if allocs[idx % len(allocs)] > MIN_BLOCK_MINUTES or abs(diff) < MIN_BLOCK_MINUTES:
                take = min(step, max(1, allocs[idx % len(allocs)] - 15))
                allocs[idx % len(allocs)] -= take
                diff += take
        idx += 1
        if idx > 1000:
            allocs[0] += diff
            break

    out = []
    for t, mins in zip(topics, allocs):
        out.append({
            **t,
            "allocated_minutes": mins,
            "allocated_hours": round(mins / 60.0, 2),
        })
    return out


def check_schedule_conflicts(
    candidate_sessions: List[Dict[str, Any]],
    availability: Dict[str, Any],
) -> List[str]:
    """Validates zero overlaps against TimetableSlot/Calendar/existing sessions and zero internal overlaps."""
    day_lookup = {d["date"]: d for d in availability["days"]}
    conflicts: List[str] = []
    by_day: Dict[str, List[Tuple[int, int, str]]] = {}

    for s in candidate_sessions:
        d_str = str(s["session_date"])[:10]
        st = _hhmm_to_min(s["start_time"])
        en = _hhmm_to_min(s["end_time"])
        if en <= st:
            conflicts.append(f"{d_str}: Invalid session duration {s['start_time']}-{s['end_time']}")
            continue
        if st == 0 or en > 24 * 60:
            conflicts.append(f"{d_str}: Session outside day bounds")

        day_info = day_lookup.get(d_str)
        if day_info:
            for blk in day_info.get("blocked_intervals", []):
                bs = _hhmm_to_min(blk["start"])
                be = _hhmm_to_min(blk["end"])
                if not (en <= bs or st >= be):
                    conflicts.append(
                        f"{d_str} {s['start_time']}-{s['end_time']} overlaps existing commitment {blk['start']}-{blk['end']}"
                    )

        for pst, pen, pname in by_day.get(d_str, []):
            if not (en <= pst or st >= pen):
                conflicts.append(
                    f"{d_str} {s['start_time']}-{s['end_time']} overlaps another study block '{pname}' ({_min_to_hhmm(pst)}-{_min_to_hhmm(pen)})"
                )
        by_day.setdefault(d_str, []).append((st, en, s.get("topic_name", "")))

    return conflicts


def build_targeted_study_schedule(
    db: Session,
    *,
    user_id: int,
    subject_id: Optional[int] = None,
    subject_name: Optional[str] = None,
    target_hours: float = 36.0,
    horizon_days: int = 7,
    start_date: Optional[date] = None,
    daily_max_hours_override: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Core deterministic planner for goals like "36 hours of DBMS in 7 days".
    Returns complete validated proposal with sessions, tasks, reminders, OR honest conflict report.
    Does NOT mutate the database; caller previews & approves before saving.
    """
    target_hours = max(0.5, float(target_hours))
    target_minutes = int(round(target_hours * 60))
    horizon_days = max(1, min(int(horizon_days), 30))

    subject = resolve_subject_for_user(
        db,
        user_id,
        subject_id=subject_id,
        subject_query=subject_name,
    )
    resolved_subject_name = subject.name if subject else (subject_name or "Academic Study")
    resolved_subject_id = subject.id if subject else None

    topics = prioritize_syllabus_topics(db, user_id, subject, subject_hint=resolved_subject_name)
    availability = get_available_study_windows(
        db,
        user_id=user_id,
        start_date=start_date,
        horizon_days=horizon_days,
        daily_max_hours_override=daily_max_hours_override,
    )

    if availability["total_available_minutes"] < target_minutes:
        shortfall_min = target_minutes - availability["total_available_minutes"]
        needed_per_day = round((target_hours / horizon_days), 2)
        needed_days = max(
            horizon_days + 1,
            int(math.ceil(target_minutes / max(60.0, availability["daily_max_study_hours"] * 60))),
        )
        raise_opt = (
            f"Raise daily_max_study_hours from {availability['daily_max_study_hours']:.1f}h to ~{min(12.0, max(availability['daily_max_study_hours'] + 1.0, needed_per_day + 0.5)):.1f}h/day with explicit confirmation."
            if needed_per_day > availability["daily_max_study_hours"]
            else "Archive, complete, or reschedule existing planned study sessions to free additional capacity within this week."
        )
        return {
            "ok": False,
            "feasible": False,
            "subject_id": resolved_subject_id,
            "subject_name": resolved_subject_name,
            "requested_hours": round(target_hours, 2),
            "requested_minutes": target_minutes,
            "available_hours": availability["total_available_hours"],
            "available_minutes": availability["total_available_minutes"],
            "shortfall_hours": round(shortfall_min / 60.0, 2),
            "horizon_days": horizon_days,
            "daily_max_study_hours": availability["daily_max_study_hours"],
            "conflict_reason": (
                f"Cannot fit {target_hours:.1f} hours inside {horizon_days} days while honoring your "
                f"existing schedule and {availability['daily_max_study_hours']:.1f}h/day study limit "
                f"({availability['total_available_hours']:.1f}h conflict-free time available)."
            ),
            "resolution_options": [
                raise_opt,
                f"Extend the deadline from {horizon_days} days to {needed_days} days.",
                f"Target {availability['total_available_hours']:.1f} hours across these {horizon_days} days.",
            ],
            "availability": availability,
            "sessions": [],
            "tasks": [],
            "reminders": [],
        }

    # Distribute target_minutes cleanly across prioritized topics
    topic_allocations = distribute_study_hours(topics, target_minutes)

    # First reserve daily budgets smoothly so workload spreads evenly across all feasible days
    usable_days = [d for d in availability["days"] if d["usable_study_minutes"] >= MIN_BLOCK_MINUTES]
    remaining_to_place = target_minutes
    day_budgets = {d["date"]: 0 for d in usable_days}
    # Balanced water-filling allocation up to each day's usable capacity
    while remaining_to_place > 0 and usable_days:
        progressed = False
        for d in usable_days:
            cap_left = d["usable_study_minutes"] - day_budgets[d["date"]]
            if cap_left <= 0:
                continue
            step = min(15, cap_left, remaining_to_place)
            day_budgets[d["date"]] += step
            remaining_to_place -= step
            progressed = True
            if remaining_to_place == 0:
                break
        if not progressed:
            break

    # Build a queue of topic slices (~preferred block size up to 90 min, minimum 30 min where possible)
    pref_block = max(MIN_BLOCK_MINUTES, min(MAX_BLOCK_MINUTES, availability["preferred_session_minutes"]))
    topic_queue: List[Dict[str, Any]] = [dict(t, rem=t["allocated_minutes"]) for t in topic_allocations]

    def pop_topic_chunk(max_len: int) -> Tuple[str, Optional[int], int]:
        collected_names: List[str] = []
        primary_unit: Optional[int] = None
        total_taken = 0
        for t in topic_queue:
            if t["rem"] <= 0:
                continue
            rem_space = max_len - total_taken
            if rem_space <= 0:
                break
            take = min(rem_space, t["rem"])
            # Avoid leaving an awkward tiny <15m orphan on this topic if it fits inside MAX_BLOCK_MINUTES
            leftover = t["rem"] - take
            if 0 < leftover < 15 and t["rem"] <= MAX_BLOCK_MINUTES and total_taken == 0:
                take = t["rem"]
            t["rem"] -= take
            total_taken += take
            if primary_unit is None:
                primary_unit = t.get("unit_number")
            collected_names.append(t["topic_name"])
            # Only combine a second topic into the same block if the first piece was short (< 30m)
            if total_taken >= 30:
                break
        if total_taken == 0:
            return f"{resolved_subject_name} Revision", None, 0
        label = " & ".join(dict.fromkeys(collected_names))[:250]
        return label, primary_unit, total_taken

    sessions: List[Dict[str, Any]] = []
    tz_name = availability["timezone"]
    for day in usable_days:
        budget = day_budgets[day["date"]]
        if budget <= 0:
            continue
        placed_today = 0
        for win in day["free_windows"]:
            if placed_today >= budget:
                break
            cur = _hhmm_to_min(win["start"])
            win_end = _hhmm_to_min(win["end"])
            while cur + 15 <= win_end and placed_today < budget:
                needed_today = budget - placed_today
                room_in_win = win_end - cur
                # Prefer pref_block, expanding up to MAX_BLOCK_MINUTES if needed to consume exact budget
                cap_block = pref_block if room_in_win >= pref_block or needed_today <= pref_block else MAX_BLOCK_MINUTES
                slot_cap = min(max(cap_block, pref_block), MAX_BLOCK_MINUTES, room_in_win, needed_today)
                if slot_cap < 15:
                    break
                topic_name, unit_no, actual_dur = pop_topic_chunk(slot_cap)
                if actual_dur <= 0:
                    break
                end_min = cur + actual_dur
                st_str = _min_to_hhmm(cur)
                en_str = _min_to_hhmm(end_min)
                sessions.append({
                    "subject_id": resolved_subject_id,
                    "topic_name": topic_name,
                    "unit_number": unit_no,
                    "session_date": day["date"],
                    "start_time": st_str,
                    "end_time": en_str,
                    "duration_minutes": actual_dur,
                    "status": "PLANNED",
                    "source": "agent",
                    "notes": f"Scheduled inside free window ({day['day_of_week']}); break enforced after session.",
                })
                placed_today += actual_dur
                cur = end_min + MIN_BUFFER_MINUTES

    # Verify exact total minutes; resolve any tiny surplus or shortfall strictly within free windows & daily caps
    actual_total = sum(s["duration_minutes"] for s in sessions)
    rem = target_minutes - actual_total
    if rem < 0:
        for s in reversed(sessions):
            if rem == 0:
                break
            if s["duration_minutes"] > 15:
                cut = min(abs(rem), s["duration_minutes"] - 15)
                s["duration_minutes"] -= cut
                st_m = _hhmm_to_min(s["start_time"])
                s["end_time"] = _min_to_hhmm(st_m + s["duration_minutes"])
                rem += cut
    elif rem > 0:
        day_map = {d["date"]: d for d in availability["days"]}
        # Pass 1: extend existing sessions that have buffer room inside their free window & daily cap
        for idx_s, s in enumerate(sessions):
            if rem <= 0:
                break
            d_info = day_map.get(s["session_date"])
            if not d_info:
                continue
            day_used = sum(x["duration_minutes"] for x in sessions if x["session_date"] == s["session_date"])
            day_cap_room = d_info["usable_study_minutes"] - day_used
            if day_cap_room <= 0 or s["duration_minutes"] >= MAX_BLOCK_MINUTES:
                continue
            s_st = _hhmm_to_min(s["start_time"])
            s_en = _hhmm_to_min(s["end_time"])
            # Find containing free window
            win_end_lim = None
            for w in d_info["free_windows"]:
                ws, we = _hhmm_to_min(w["start"]), _hhmm_to_min(w["end"])
                if s_st >= ws and s_en <= we:
                    win_end_lim = we
                    break
            if win_end_lim is None:
                continue
            # Also honor buffer before next session on same day
            for x in sessions:
                if x is not s and x["session_date"] == s["session_date"]:
                    x_st = _hhmm_to_min(x["start_time"])
                    if x_st >= s_en:
                        win_end_lim = min(win_end_lim, x_st - MIN_BUFFER_MINUTES)
            add_max = min(rem, day_cap_room, MAX_BLOCK_MINUTES - s["duration_minutes"], win_end_lim - s_en)
            if add_max > 0:
                s["duration_minutes"] += add_max
                s["end_time"] = _min_to_hhmm(s_en + add_max)
                rem -= add_max

        # Pass 2: place any still-remaining minutes into unused gaps across usable days
        if rem > 0:
            for d in usable_days:
                if rem <= 0:
                    break
                day_used = sum(x["duration_minutes"] for x in sessions if x["session_date"] == d["date"])
                day_cap_room = d["usable_study_minutes"] - day_used
                if day_cap_room < 15:
                    continue
                used_intervals = sorted(
                    (_hhmm_to_min(x["start_time"]), _hhmm_to_min(x["end_time"]))
                    for x in sessions
                    if x["session_date"] == d["date"]
                )
                for w in d["free_windows"]:
                    if rem <= 0 or day_cap_room <= 0:
                        break
                    ws, we = _hhmm_to_min(w["start"]), _hhmm_to_min(w["end"])
                    free_sub = _subtract_intervals([(ws, we)], used_intervals, pad=MIN_BUFFER_MINUTES)
                    for fs, fe in free_sub:
                        add_len = min(rem, day_cap_room, MAX_BLOCK_MINUTES, fe - fs)
                        if add_len >= 15:
                            topic_name, unit_no, taken = pop_topic_chunk(add_len)
                            dur = add_len
                            sessions.append({
                                "subject_id": resolved_subject_id,
                                "topic_name": topic_name,
                                "unit_number": unit_no,
                                "session_date": d["date"],
                                "start_time": _min_to_hhmm(fs),
                                "end_time": _min_to_hhmm(fs + dur),
                                "duration_minutes": dur,
                                "status": "PLANNED",
                                "source": "agent",
                                "notes": f"Scheduled inside free window ({d['day_of_week']}).",
                            })
                            rem -= dur
                            day_cap_room -= dur
                            used_intervals.append((fs, fs + dur))
                            break

    actual_total = sum(s["duration_minutes"] for s in sessions)
    conflicts = check_schedule_conflicts(sessions, availability)

    # Generate aligned daily tasks & 15-min-prior reminders for each session
    tasks: List[Dict[str, Any]] = []
    by_date_topics: Dict[str, List[Dict[str, Any]]] = {}
    for s in sessions:
        by_date_topics.setdefault(s["session_date"], []).append(s)

    for idx_day, (d_str, day_sess) in enumerate(sorted(by_date_topics.items()), start=1):
        unique_topics = list(dict.fromkeys(s["topic_name"] for s in day_sess))
        day_mins = sum(s["duration_minutes"] for s in day_sess)
        tasks.append({
            "subject_id": resolved_subject_id,
            "title": f"Day {idx_day} ({resolved_subject_name}): {', '.join(unique_topics[:2])}"[:255],
            "task_type": "EXAM_PREP" if idx_day == len(by_date_topics) else "STUDY",
            "topic_name": unique_topics[0],
            "unit_number": day_sess[0].get("unit_number"),
            "scheduled_date": d_str,
            "duration_minutes": day_mins,
            "priority": 1 if idx_day <= 2 else 2,
            "notes": f"{len(day_sess)} study block(s) totaling {day_mins / 60:.2f}h: {', '.join(unique_topics)}.",
        })

    reminders: List[Dict[str, Any]] = []
    for idx_s, s in enumerate(sessions):
        d_obj = date.fromisoformat(s["session_date"])
        rem_utc = _local_to_utc(d_obj, s["start_time"], tz_name, subtract_minutes=15)
        reminders.append({
            "session_index": idx_s,
            "title": f"Study {resolved_subject_name}: {s['topic_name']} ({s['start_time']}–{s['end_time']})"[:255],
            "remind_at": rem_utc.isoformat(),
            "channel": "in_app",
            "status": "PENDING",
        })

    valid_exact = (actual_total == target_minutes) and (len(conflicts) == 0)
    return {
        "ok": valid_exact,
        "feasible": valid_exact,
        "subject_id": resolved_subject_id,
        "subject_name": resolved_subject_name,
        "requested_hours": round(target_hours, 2),
        "requested_minutes": target_minutes,
        "planned_hours": round(actual_total / 60.0, 2),
        "planned_minutes": actual_total,
        "horizon_days": horizon_days,
        "timezone": tz_name,
        "daily_max_study_hours": availability["daily_max_study_hours"],
        "conflicts": conflicts,
        "topic_allocations": [
            {
                "topic_name": t["topic_name"],
                "unit_number": t.get("unit_number"),
                "allocated_hours": t["allocated_hours"],
                "allocated_minutes": t["allocated_minutes"],
                "is_weak": t["is_weak"],
            }
            for t in topic_allocations
        ],
        "sessions": sessions,
        "tasks": tasks,
        "reminders": reminders,
        "availability_summary": {
            "start_date": availability["start_date"],
            "end_date": availability["end_date"],
            "total_available_hours": availability["total_available_hours"],
            "total_blocked_class_hours": availability["total_blocked_class_hours"],
        },
    }


def calculate_remaining_study_hours(
    db: Session,
    *,
    user_id: int,
    subject_id: Optional[int] = None,
    plan_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Computes verified planned vs completed vs missed hours (never assumes PLANNED == COMPLETED)."""
    sessions = list_study_sessions(db, user_id=user_id, subject_id=subject_id, plan_id=plan_id)
    planned_min = sum(s.duration_minutes for s in sessions if s.status != "CANCELLED")
    completed_min = sum(s.duration_minutes for s in sessions if s.status == "COMPLETED")
    missed_sessions = [s for s in sessions if s.status == "MISSED"]
    missed_min = sum(s.duration_minutes for s in missed_sessions)
    upcoming_planned = [s for s in sessions if s.status == "PLANNED"]
    remaining_min = sum(s.duration_minutes for s in upcoming_planned) + missed_min
    return {
        "total_sessions": len(sessions),
        "planned_hours": round(planned_min / 60.0, 2),
        "completed_hours": round(completed_min / 60.0, 2),
        "missed_hours": round(missed_min / 60.0, 2),
        "remaining_hours": round(remaining_min / 60.0, 2),
        "completed_minutes": completed_min,
        "missed_minutes": missed_min,
        "remaining_minutes": remaining_min,
        "missed_session_ids": [s.id for s in missed_sessions],
    }


def plan_missed_session_reschedule(
    db: Session,
    *,
    user_id: int,
    session_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    horizon_days: int = 7,
) -> Dict[str, Any]:
    """Proposes conflict-free rescheduling for missed StudySessions (updating existing records, not duplicating)."""
    missed_rows = list_study_sessions(db, user_id=user_id, subject_id=subject_id, status="MISSED")
    if session_id is not None:
        specific = [
            s
            for s in list_study_sessions(db, user_id=user_id)
            if s.id == session_id
        ]
        if specific and specific[0] not in missed_rows:
            missed_rows = specific
    if not missed_rows:
        # Also detect overdue PLANNED sessions in the past cleanly
        now_local = _now_in_tz(_load_user_preferences(db, user_id)["timezone"])
        past_planned = [
            s
            for s in list_study_sessions(db, user_id=user_id, subject_id=subject_id, status="PLANNED")
            if s.session_date < now_local.date()
        ]
        missed_rows = past_planned

    if not missed_rows:
        return {
            "ok": True,
            "has_missed": False,
            "message": "No missed or overdue study sessions found.",
            "reschedules": [],
        }

    availability = get_available_study_windows(db, user_id=user_id, horizon_days=horizon_days)
    total_needed = sum(s.duration_minutes for s in missed_rows)
    if availability["total_available_minutes"] < total_needed:
        return {
            "ok": False,
            "has_missed": True,
            "conflict_reason": (
                f"Need {total_needed / 60:.1f}h to reschedule {len(missed_rows)} missed session(s), "
                f"but only {availability['total_available_hours']:.1f}h free in next {horizon_days} days."
            ),
            "reschedules": [],
            "availability": availability,
        }

    reschedules: List[Dict[str, Any]] = []
    # Greedily place each missed session inside free windows updating existing session ID
    day_used: Dict[str, List[Tuple[int, int]]] = {}
    for m in missed_rows:
        placed = False
        for day in availability["days"]:
            if placed:
                break
            already = sum(e - st for st, e in day_used.get(day["date"], []))
            if already + m.duration_minutes > day["usable_study_minutes"]:
                continue
            for win in day["free_windows"]:
                ws = _hhmm_to_min(win["start"])
                we = _hhmm_to_min(win["end"])
                for u_st, u_en in day_used.get(day["date"], []):
                    if ws < u_en + MIN_BUFFER_MINUTES and we > u_st:
                        ws = max(ws, u_en + MIN_BUFFER_MINUTES)
                if we - ws >= m.duration_minutes:
                    st_str = _min_to_hhmm(ws)
                    en_str = _min_to_hhmm(ws + m.duration_minutes)
                    reschedules.append({
                        "session_id": m.id,
                        "topic_name": m.topic_name,
                        "subject_id": m.subject_id,
                        "old_date": m.session_date.isoformat(),
                        "old_time": f"{m.start_time}-{m.end_time}",
                        "new_date": day["date"],
                        "new_start_time": st_str,
                        "new_end_time": en_str,
                        "duration_minutes": m.duration_minutes,
                    })
                    day_used.setdefault(day["date"], []).append((ws, ws + m.duration_minutes))
                    placed = True
                    break

    return {
        "ok": len(reschedules) == len(missed_rows),
        "has_missed": True,
        "missed_count": len(missed_rows),
        "rescheduled_minutes": sum(r["duration_minutes"] for r in reschedules),
        "reschedules": reschedules,
    }
