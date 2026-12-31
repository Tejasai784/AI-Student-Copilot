"""Connected Application Utility Tools for Autonomous Study Agent 3.0.

Bridges all remaining AI Student Copilot utilities directly into the central ToolRegistry:
  - Code Battle (catalog, start timed battle, history, leaderboard)
  - Code IDE (list saved programs, save program, execute code in 11 languages + SQL)
  - Academic Calendar & Timetable (list/add/delete calendar events, add/delete timetable slots)
  - Scientific Calculator (safe AST trig DEG/RAD, inverse trig, log/ln, nPr/nCr/!, solvers, matrices, stats, base conversion)
  - Course Materials (list uploaded study PDFs/documents)
"""
from __future__ import annotations

import ast
import cmath
import math
import operator
import statistics
from datetime import date
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from database.crud import get_documents
from database.database import get_db
from database.models import AcademicCalendarEvent, CodeProgram, TimetableSlot
from services.code_battle_service import (
    get_catalog_summary,
    get_leaderboard,
    list_user_attempts,
    start_battle,
)
from services.code_execution_service import SUPPORTED_LANGUAGES, execute_code
from tools.registry import BaseTool
from tools.schemas import (
    AddCalendarEventInput,
    AddTimetableSlotInput,
    CodeBattleCatalogInput,
    CodeBattleHistoryInput,
    CodeBattleStartInput,
    DeleteByIdInput,
    GetCalendarEventsInput,
    ListMaterialsInput,
    ListSavedProgramsInput,
    RunCodeIdeInput,
    SaveCodeProgramInput,
    ScientificCalcInput,
)

ALLOWED_EVENT_TYPES = {"CLASSWORK", "EXAM", "HOLIDAY", "LAB", "DEADLINE", "EVENT"}
ALLOWED_SLOT_TYPES = {"LECTURE", "LAB", "TUTORIAL", "BREAK"}
WEEKDAY_MAP = {
    "mon": "Monday", "monday": "Monday",
    "tue": "Tuesday", "tues": "Tuesday", "tuesday": "Tuesday",
    "wed": "Wednesday", "wednesday": "Wednesday",
    "thu": "Thursday", "thur": "Thursday", "thurs": "Thursday", "thursday": "Thursday",
    "fri": "Friday", "friday": "Friday",
    "sat": "Saturday", "saturday": "Saturday",
}


def _run_scoped(kwargs: Dict[str, Any], fn: Callable[[Session, int], Dict[str, Any]]) -> Dict[str, Any]:
    ctx_db = kwargs.get("_ctx_db")
    raw_uid = kwargs.get("_ctx_user_id")
    user_id = int(raw_uid) if raw_uid is not None else 1
    if ctx_db is not None:
        return fn(ctx_db, user_id)
    with get_db() as db:
        return fn(db, user_id)


def _scope_user(query, column, user_id: int):
    if user_id == 1:
        return query.filter(or_(column == 1, column.is_(None)))
    return query.filter(column == user_id)


def _normalize_hhmm(raw: str) -> str:
    parts = str(raw or "").strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid time '{raw}'. Expected 24-hour HH:MM format.")
    h, m = int(parts[0]), int(parts[1])
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError(f"Out-of-range time '{raw}'.")
    return f"{h:02d}:{m:02d}"


# ============================================================================
# Safe Scientific Calculator Engine (AST-based, zero eval())
# ============================================================================

def _safe_eval_scientific(expression: str, angle_mode: str = "DEG") -> float:
    is_deg = (angle_mode or "DEG").strip().upper() != "RAD"
    to_rad = (lambda x: math.radians(x)) if is_deg else (lambda x: float(x))
    from_rad = (lambda x: math.degrees(x)) if is_deg else (lambda x: float(x))

    allowed_funcs = {
        "sin": lambda x: math.sin(to_rad(x)),
        "cos": lambda x: math.cos(to_rad(x)),
        "tan": lambda x: math.tan(to_rad(x)),
        "asin": lambda x: from_rad(math.asin(x)),
        "acos": lambda x: from_rad(math.acos(x)),
        "atan": lambda x: from_rad(math.atan(x)),
        "sinh": math.sinh,
        "cosh": math.cosh,
        "tanh": math.tanh,
        "sqrt": math.sqrt,
        "cbrt": lambda x: math.copysign(abs(x) ** (1.0 / 3.0), x),
        "abs": abs,
        "log": lambda x, b=10.0: math.log(x, b),
        "log10": math.log10,
        "log2": math.log2,
        "ln": math.log,
        "exp": math.exp,
        "floor": math.floor,
        "ceil": math.ceil,
        "round": round,
        "pow": math.pow,
        "fact": lambda n: math.factorial(int(n)),
        "factorial": lambda n: math.factorial(int(n)),
        "npr": lambda n, r: math.perm(int(n), int(r)),
        "ncr": lambda n, r: math.comb(int(n), int(r)),
        "perm": lambda n, r: math.perm(int(n), int(r)),
        "comb": lambda n, r: math.comb(int(n), int(r)),
        "mod": lambda a, b: a % b,
        "reciprocal": lambda x: 1.0 / x,
    }
    allowed_consts = {
        "pi": math.pi,
        "e": math.e,
        "tau": math.tau,
    }
    bin_ops = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
    }
    unary_ops = {
        ast.UAdd: operator.pos,
        ast.USub: operator.neg,
    }

    expr_norm = (
        (expression or "")
        .replace("^", "**")
        .replace("×", "*")
        .replace("÷", "/")
        .replace("−", "-")
        .replace("π", "pi")
        .strip()
    )
    if not expr_norm:
        raise ValueError("Expression cannot be empty.")

    tree = ast.parse(expr_norm, mode="eval")

    def _eval(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.Name):
            key = node.id.lower()
            if key in allowed_consts:
                return allowed_consts[key]
            raise ValueError(f"Unknown symbol '{node.id}'.")
        if isinstance(node, ast.BinOp) and type(node.op) in bin_ops:
            left = _eval(node.left)
            right = _eval(node.right)
            if isinstance(node.op, ast.Pow) and abs(float(right)) > 1000:
                raise ValueError("Exponent too large (max |exponent| = 1000).")
            return bin_ops[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in unary_ops:
            return unary_ops[type(node.op)](_eval(node.operand))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fname = node.func.id.lower()
            if fname not in allowed_funcs:
                raise ValueError(f"Unsupported function '{node.func.id}'.")
            if node.keywords:
                raise ValueError("Keyword arguments are not allowed.")
            args = [_eval(a) for a in node.args]
            if fname in ("fact", "factorial") and (args[0] < 0 or args[0] > 170):
                raise ValueError("Factorial input must be between 0 and 170.")
            return allowed_funcs[fname](*args)
        raise ValueError(f"Unsupported expression construct: {type(node).__name__}.")

    val = _eval(tree)
    return round(float(val), 10)


def _matrix_det(m: List[List[float]]) -> float:
    n = len(m)
    if n == 0 or any(len(row) != n for row in m):
        raise ValueError("Determinant requires a non-empty square matrix.")
    if n > 6:
        raise ValueError("Matrix size limited to 6x6.")
    if n == 1:
        return float(m[0][0])
    if n == 2:
        return float(m[0][0] * m[1][1] - m[0][1] * m[1][0])
    det = 0.0
    for col in range(n):
        minor = [[m[r][c] for c in range(n) if c != col] for r in range(1, n)]
        det += ((-1) ** col) * m[0][col] * _matrix_det(minor)
    return float(det)


def _matrix_inverse(m: List[List[float]]) -> List[List[float]]:
    n = len(m)
    if n == 0 or any(len(row) != n for row in m):
        raise ValueError("Inverse requires a square matrix.")
    if n > 6:
        raise ValueError("Matrix size limited to 6x6.")
    aug = [
        [float(m[r][c]) for c in range(n)] + [1.0 if r == c else 0.0 for c in range(n)]
        for r in range(n)
    ]
    for i in range(n):
        pivot_row = max(range(i, n), key=lambda r: abs(aug[r][i]))
        if abs(aug[pivot_row][i]) < 1e-12:
            raise ValueError("Matrix is singular and not invertible (det = 0).")
        aug[i], aug[pivot_row] = aug[pivot_row], aug[i]
        piv = aug[i][i]
        aug[i] = [v / piv for v in aug[i]]
        for r in range(n):
            if r == i:
                continue
            factor = aug[r][i]
            aug[r] = [aug[r][c] - factor * aug[i][c] for c in range(2 * n)]
    return [[round(aug[r][c + n], 8) for c in range(n)] for r in range(n)]


# ============================================================================
# Code Battle Tools (4 tools)
# ============================================================================

class GetCodeBattleCatalogTool(BaseTool):
    name = "get_code_battle_catalog"
    description = "Returns Code Battle problem counts by difficulty, available languages, checklist coverage, and the student's battle stats."
    category = "read"
    inject_context = True
    args_model = CodeBattleCatalogInput

    def execute(self, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            cat = get_catalog_summary(db, user_id)
            return {
                "ok": True,
                "total_problems": cat["total_problems"],
                "by_difficulty": cat["by_difficulty"],
                "difficulty_meta": cat["difficulty_meta"],
                "languages": [l["id"] for l in cat["languages"]],
                "checklist_total": cat["checklist_total"],
                "user_stats": cat["user_stats"],
            }
        return _run_scoped(kwargs, _fn)


class StartCodeBattleTool(BaseTool):
    name = "start_code_battle"
    description = "Starts a timed Code Battle coding contest session with specified problem count, difficulty (low/medium/high), and language."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = CodeBattleStartInput

    def execute(
        self,
        num_problems: int = 2,
        difficulty: str = "low",
        language: str = "python",
        include_online: bool = True,
        generation_mode: str = "smart_mix",
        anti_copy_enabled: bool = True,
        custom_time_minutes: Optional[int] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            res = start_battle(
                db,
                user_id=user_id,
                num_problems=num_problems,
                difficulty=difficulty,
                language=language,
                include_online=include_online,
                generation_mode=generation_mode,
                anti_copy_enabled=anti_copy_enabled,
                custom_time_minutes=custom_time_minutes,
                commit=False,
            )
            return {
                "ok": True,
                "attempt_id": res["id"],
                "title": res["title"],
                "difficulty": res["difficulty"],
                "language": res["language"],
                "time_limit_minutes": round(res["time_limit_seconds"] / 60.0, 1),
                "problems": [
                    {"id": p["id"], "title": p["title"], "topic": p["topic"], "points": p["points"]}
                    for p in res.get("problems", [])
                ],
                "link": "/code_battle",
            }
        return _run_scoped(kwargs, _fn)


class GetCodeBattleHistoryTool(BaseTool):
    name = "get_code_battle_history"
    description = "Retrieves the student's recent Code Battle contest attempts, scores, accuracies, and solved counts."
    category = "read"
    inject_context = True
    args_model = CodeBattleHistoryInput

    def execute(self, limit: int = 10, **kwargs) -> Dict[str, Any]:
        return _run_scoped(kwargs, lambda db, uid: {"ok": True, "attempts": list_user_attempts(db, uid, limit=limit)})


class GetCodeBattleLeaderboardTool(BaseTool):
    name = "get_code_battle_leaderboard"
    description = "Returns the Code Battle leaderboard ranking students by total score and average accuracy."
    category = "read"
    inject_context = True
    args_model = CodeBattleHistoryInput

    def execute(self, limit: int = 10, **kwargs) -> Dict[str, Any]:
        return _run_scoped(kwargs, lambda db, _uid: {"ok": True, "leaderboard": get_leaderboard(db, limit=limit)})


# ============================================================================
# Code IDE Tools (3 tools)
# ============================================================================

class ListSavedProgramsTool(BaseTool):
    name = "list_saved_programs"
    description = "Lists programs saved by the student in the Online Code IDE."
    category = "read"
    inject_context = True
    args_model = ListSavedProgramsInput

    def execute(self, language: Optional[str] = None, limit: int = 20, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            q = _scope_user(db.query(CodeProgram), CodeProgram.user_id, user_id)
            if language and language.strip():
                q = q.filter(CodeProgram.language == language.strip().lower())
            rows = q.order_by(CodeProgram.updated_at.desc(), CodeProgram.id.desc()).limit(limit).all()
            return {
                "ok": True,
                "count": len(rows),
                "programs": [
                    {
                        "id": r.id,
                        "title": r.title,
                        "language": r.language,
                        "last_status": r.last_status,
                        "code_preview": (r.code or "")[:200],
                    }
                    for r in rows
                ],
            }
        return _run_scoped(kwargs, _fn)


class SaveCodeProgramTool(BaseTool):
    name = "save_code_program"
    description = "Saves a complete program into the student's Online Code IDE workspace."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = SaveCodeProgramInput

    def execute(
        self,
        title: str,
        language: str,
        code: str,
        stdin: str = "",
        companion_html: Optional[str] = None,
        test_cases: Optional[List[Dict[str, Any]]] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        import json

        lang = (language or "python").strip().lower()
        if lang not in SUPPORTED_LANGUAGES:
            return {"ok": False, "error": f"Unsupported language '{language}'.", "error_code": "INVALID_LANGUAGE"}

        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            row = CodeProgram(
                user_id=user_id,
                title=title.strip()[:160],
                language=lang,
                code=code,
                stdin=stdin or "",
                companion_html=companion_html,
                test_cases_json=json.dumps(test_cases or []),
            )
            db.add(row)
            db.flush()
            return {
                "ok": True,
                "program_id": row.id,
                "title": row.title,
                "language": row.language,
                "link": "/code_ide",
            }
        return _run_scoped(kwargs, _fn)


class RunCodeIdeTool(BaseTool):
    name = "run_code_ide"
    description = "Compiles and runs student code using the Code IDE engine (supports Python, C, C++, Java, JavaScript, Rust, Go, PHP, SQL, HTML, CSS)."
    category = "read"
    supports_thread_timeout = True
    timeout_seconds = 35.0
    args_model = RunCodeIdeInput

    def execute(self, language: str, code: str, stdin: str = "", **kwargs) -> Dict[str, Any]:
        lang = (language or "python").strip().lower()
        if lang not in SUPPORTED_LANGUAGES:
            return {"ok": False, "error": f"Unsupported language '{language}'.", "error_code": "INVALID_LANGUAGE"}
        res = execute_code(lang, code, stdin or "")
        return {
            "ok": bool(res.get("ok")),
            "language": lang,
            "engine_used": res.get("engine_used"),
            "status": res.get("status"),
            "stdout": (res.get("stdout") or "")[:4000],
            "stderr": (res.get("stderr") or "")[:2000],
            "compile_output": (res.get("compile_output") or "")[:2000],
            "exit_code": res.get("exit_code"),
            "time_ms": res.get("time_ms"),
            "is_preview": res.get("is_preview", False),
        }


# ============================================================================
# Academic Calendar & Timetable Tools (5 tools)
# ============================================================================

class GetCalendarEventsTool(BaseTool):
    name = "get_calendar_events"
    description = "Lists the student's semester academic calendar events (exams, holidays, classwork, labs, deadlines)."
    category = "read"
    inject_context = True
    args_model = GetCalendarEventsInput

    def execute(self, semester: Optional[str] = None, event_type: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            q = _scope_user(db.query(AcademicCalendarEvent), AcademicCalendarEvent.user_id, user_id)
            if semester and semester.strip():
                q = q.filter(AcademicCalendarEvent.semester == semester.strip())
            if event_type and event_type.strip():
                q = q.filter(AcademicCalendarEvent.event_type == event_type.strip().upper())
            rows = q.order_by(AcademicCalendarEvent.start_date.asc(), AcademicCalendarEvent.id.asc()).all()
            return {
                "ok": True,
                "count": len(rows),
                "events": [
                    {
                        "id": r.id,
                        "semester": r.semester,
                        "title": r.title,
                        "event_type": r.event_type,
                        "start_date": r.start_date.isoformat(),
                        "end_date": (r.end_date or r.start_date).isoformat(),
                        "notes": r.notes,
                    }
                    for r in rows
                ],
            }
        return _run_scoped(kwargs, _fn)


class AddCalendarEventTool(BaseTool):
    name = "add_calendar_event"
    description = "Adds an event (CLASSWORK, EXAM, HOLIDAY, LAB, DEADLINE, or EVENT) to the student's Academic Calendar."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = AddCalendarEventInput

    def execute(
        self,
        title: str,
        event_type: str = "EVENT",
        start_date: str = "",
        end_date: Optional[str] = None,
        semester: str = "Current Semester",
        notes: Optional[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        ev_type = (event_type or "EVENT").strip().upper()
        if ev_type not in ALLOWED_EVENT_TYPES:
            return {"ok": False, "error": f"Invalid event_type '{event_type}'.", "error_code": "INVALID_EVENT_TYPE"}
        try:
            s_date = date.fromisoformat(str(start_date).strip()[:10])
            e_date = date.fromisoformat(str(end_date).strip()[:10]) if end_date else s_date
        except Exception as exc:
            return {"ok": False, "error": f"Invalid ISO date: {exc}", "error_code": "INVALID_DATE"}
        if e_date < s_date:
            return {"ok": False, "error": "end_date cannot be earlier than start_date.", "error_code": "INVALID_DATE_RANGE"}

        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            ev = AcademicCalendarEvent(
                user_id=user_id,
                semester=(semester or "Current Semester").strip()[:60],
                title=title.strip()[:200],
                event_type=ev_type,
                start_date=s_date,
                end_date=e_date,
                notes=notes.strip() if notes and notes.strip() else None,
            )
            db.add(ev)
            db.flush()
            return {
                "ok": True,
                "event_id": ev.id,
                "title": ev.title,
                "event_type": ev.event_type,
                "start_date": ev.start_date.isoformat(),
                "end_date": ev.end_date.isoformat(),
                "link": "/calendar",
            }
        return _run_scoped(kwargs, _fn)


class DeleteCalendarEventTool(BaseTool):
    name = "delete_calendar_event"
    description = "Deletes an Academic Calendar event owned by the student using its record_id."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = DeleteByIdInput

    def execute(self, record_id: int, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            ev = _scope_user(
                db.query(AcademicCalendarEvent).filter(AcademicCalendarEvent.id == record_id),
                AcademicCalendarEvent.user_id,
                user_id,
            ).first()
            if not ev:
                return {"ok": False, "error": f"Calendar event #{record_id} not found.", "error_code": "NOT_FOUND"}
            title = ev.title
            db.delete(ev)
            db.flush()
            return {"ok": True, "deleted_event_id": record_id, "title": title}
        return _run_scoped(kwargs, _fn)


class AddTimetableSlotTool(BaseTool):
    name = "add_timetable_slot"
    description = "Adds a recurring weekly class period to the student's Daily Section Timetable."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = AddTimetableSlotInput

    def execute(
        self,
        day_of_week: str,
        start_time: str,
        end_time: str,
        subject_name: str,
        subject_code: Optional[str] = None,
        period_number: int = 1,
        faculty: Optional[str] = None,
        room: Optional[str] = None,
        slot_type: str = "LECTURE",
        semester: str = "Current Semester",
        section: str = "Section A",
        **kwargs,
    ) -> Dict[str, Any]:
        day = WEEKDAY_MAP.get((day_of_week or "").strip().lower())
        if not day:
            return {"ok": False, "error": "day_of_week must be Monday through Saturday.", "error_code": "INVALID_DAY"}
        s_type = (slot_type or "LECTURE").strip().upper()
        if s_type not in ALLOWED_SLOT_TYPES:
            return {"ok": False, "error": f"Invalid slot_type '{slot_type}'.", "error_code": "INVALID_SLOT_TYPE"}
        try:
            st = _normalize_hhmm(start_time)
            et = _normalize_hhmm(end_time)
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "error_code": "INVALID_TIME"}
        if et <= st:
            return {"ok": False, "error": "end_time must be after start_time.", "error_code": "INVALID_TIME_RANGE"}

        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            slot = TimetableSlot(
                user_id=user_id,
                semester=(semester or "Current Semester").strip()[:60],
                section=(section or "Section A").strip()[:40],
                day_of_week=day,
                period_number=int(period_number),
                start_time=st,
                end_time=et,
                subject_name=subject_name.strip()[:150],
                subject_code=subject_code.strip()[:40] if subject_code and subject_code.strip() else None,
                faculty=faculty.strip()[:120] if faculty and faculty.strip() else None,
                room=room.strip()[:80] if room and room.strip() else None,
                slot_type=s_type,
            )
            db.add(slot)
            db.flush()
            return {
                "ok": True,
                "slot_id": slot.id,
                "day_of_week": slot.day_of_week,
                "start_time": slot.start_time,
                "end_time": slot.end_time,
                "subject_name": slot.subject_name,
                "link": "/calendar",
            }
        return _run_scoped(kwargs, _fn)


class DeleteTimetableSlotTool(BaseTool):
    name = "delete_timetable_slot"
    description = "Deletes a class period from the student's Daily Section Timetable using its record_id."
    category = "execution"
    requires_approval = True
    inject_context = True
    args_model = DeleteByIdInput

    def execute(self, record_id: int, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            slot = _scope_user(
                db.query(TimetableSlot).filter(TimetableSlot.id == record_id),
                TimetableSlot.user_id,
                user_id,
            ).first()
            if not slot:
                return {"ok": False, "error": f"Timetable slot #{record_id} not found.", "error_code": "NOT_FOUND"}
            label = f"{slot.day_of_week} {slot.start_time}-{slot.end_time} {slot.subject_name}"
            db.delete(slot)
            db.flush()
            return {"ok": True, "deleted_slot_id": record_id, "label": label}
        return _run_scoped(kwargs, _fn)


# ============================================================================
# Scientific Calculator Tool (1 engineering tool, zero eval())
# ============================================================================

class ScientificCalculatorTool(BaseTool):
    name = "scientific_calculator"
    description = (
        "Engineering Scientific Calculator supporting trig (DEG/RAD), inverse trig, hyperbolic, log/ln, "
        "factorial/nPr/nCr, linear & quadratic equation solvers (real & complex roots), matrix ops (add/mul/det/inv/transpose), "
        "statistics (mean/median/variance/std), and DEC/BIN/OCT/HEX base conversion."
    )
    category = "read"
    args_model = ScientificCalcInput

    def execute(
        self,
        operation: str = "eval",
        expression: Optional[str] = None,
        angle_mode: str = "DEG",
        coefficients: Optional[List[float]] = None,
        matrix_a: Optional[List[List[float]]] = None,
        matrix_b: Optional[List[List[float]]] = None,
        values: Optional[List[float]] = None,
        value: Optional[str] = None,
        from_base: int = 10,
        to_base: int = 2,
        **kwargs,
    ) -> Dict[str, Any]:
        op = (operation or "eval").strip().lower()
        try:
            if op == "eval":
                res = _safe_eval_scientific(expression or "", angle_mode=angle_mode)
                return {"ok": True, "operation": "eval", "expression": expression, "angle_mode": angle_mode.upper(), "result": res}

            if op == "linear":
                if not coefficients or len(coefficients) != 2:
                    return {"ok": False, "error": "Provide coefficients [a, b] for a*x + b = 0.", "error_code": "INVALID_ARGS"}
                a, b = float(coefficients[0]), float(coefficients[1])
                if abs(a) < 1e-12:
                    return {"ok": False, "error": "Coefficient 'a' cannot be zero.", "error_code": "DEGENERATE_EQUATION"}
                return {"ok": True, "operation": "linear", "equation": f"{a}x + {b} = 0", "roots": [round(-b / a, 8)]}

            if op == "quadratic":
                if not coefficients or len(coefficients) != 3:
                    return {"ok": False, "error": "Provide coefficients [a, b, c] for a*x^2 + b*x + c = 0.", "error_code": "INVALID_ARGS"}
                a, b, c = float(coefficients[0]), float(coefficients[1]), float(coefficients[2])
                if abs(a) < 1e-12:
                    return {"ok": False, "error": "Coefficient 'a' cannot be zero for a quadratic equation.", "error_code": "DEGENERATE_EQUATION"}
                disc = b * b - 4.0 * a * c
                r1 = (-b + cmath.sqrt(disc)) / (2.0 * a)
                r2 = (-b - cmath.sqrt(disc)) / (2.0 * a)
                fmt = lambda z: round(z.real, 8) if abs(z.imag) < 1e-10 else f"{round(z.real, 6)} {'+' if z.imag >= 0 else '-'} {round(abs(z.imag), 6)}i"
                return {
                    "ok": True,
                    "operation": "quadratic",
                    "equation": f"{a}x^2 + {b}x + {c} = 0",
                    "discriminant": round(disc, 8),
                    "roots": [fmt(r1), fmt(r2)],
                    "is_complex": disc < 0,
                }

            if op in {"matrix_add", "matrix_mul", "matrix_det", "matrix_inv", "matrix_transpose"}:
                if not matrix_a:
                    return {"ok": False, "error": "matrix_a is required.", "error_code": "INVALID_ARGS"}
                if op == "matrix_det":
                    return {"ok": True, "operation": op, "determinant": round(_matrix_det(matrix_a), 8)}
                if op == "matrix_inv":
                    return {"ok": True, "operation": op, "result": _matrix_inverse(matrix_a)}
                if op == "matrix_transpose":
                    return {"ok": True, "operation": op, "result": [[matrix_a[r][c] for r in range(len(matrix_a))] for c in range(len(matrix_a[0]))]}
                if not matrix_b:
                    return {"ok": False, "error": "matrix_b is required.", "error_code": "INVALID_ARGS"}
                if op == "matrix_add":
                    if len(matrix_a) != len(matrix_b) or any(len(ra) != len(rb) for ra, rb in zip(matrix_a, matrix_b)):
                        return {"ok": False, "error": "Matrices must have identical dimensions.", "error_code": "DIMENSION_MISMATCH"}
                    res = [[round(float(matrix_a[r][c]) + float(matrix_b[r][c]), 8) for c in range(len(matrix_a[0]))] for r in range(len(matrix_a))]
                    return {"ok": True, "operation": op, "result": res}
                # matrix_mul
                if len(matrix_a[0]) != len(matrix_b):
                    return {"ok": False, "error": "Incompatible matrix dimensions for multiplication.", "error_code": "DIMENSION_MISMATCH"}
                cols_b = len(matrix_b[0])
                inner = len(matrix_b)
                res = [
                    [round(sum(float(matrix_a[r][k]) * float(matrix_b[k][c]) for k in range(inner)), 8) for c in range(cols_b)]
                    for r in range(len(matrix_a))
                ]
                return {"ok": True, "operation": op, "result": res}

            if op == "stats":
                if not values:
                    return {"ok": False, "error": "Provide a non-empty list of values.", "error_code": "INVALID_ARGS"}
                nums = [float(v) for v in values]
                return {
                    "ok": True,
                    "operation": "stats",
                    "count": len(nums),
                    "sum": round(sum(nums), 8),
                    "mean": round(statistics.fmean(nums), 8),
                    "median": round(statistics.median(nums), 8),
                    "min": min(nums),
                    "max": max(nums),
                    "population_variance": round(statistics.pvariance(nums), 8),
                    "population_std": round(statistics.pstdev(nums), 8),
                    "sample_std": round(statistics.stdev(nums), 8) if len(nums) > 1 else 0.0,
                }

            if op == "base_convert":
                if from_base not in (2, 8, 10, 16) or to_base not in (2, 8, 10, 16):
                    return {"ok": False, "error": "Supported bases are 2, 8, 10, and 16.", "error_code": "INVALID_BASE"}
                raw_val = str(value or "").strip()
                n = int(raw_val, from_base)
                sign = "-" if n < 0 else ""
                mag = abs(n)
                conv = {
                    2: bin(mag)[2:],
                    8: oct(mag)[2:],
                    10: str(mag),
                    16: hex(mag)[2:].upper(),
                }[to_base]
                return {
                    "ok": True,
                    "operation": "base_convert",
                    "input": raw_val,
                    "from_base": from_base,
                    "to_base": to_base,
                    "result": f"{sign}{conv}",
                    "decimal": n,
                }

            return {"ok": False, "error": f"Unknown operation '{operation}'.", "error_code": "UNKNOWN_OPERATION"}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "error_code": "CALC_ERROR"}


# ============================================================================
# Course Materials Listing Tool (1 tool)
# ============================================================================

class ListStudyMaterialsTool(BaseTool):
    name = "list_study_materials"
    description = "Lists uploaded course materials, PDFs, DOCX, and study notes belonging to the student."
    category = "read"
    inject_context = True
    args_model = ListMaterialsInput

    def execute(self, subject_id: Optional[int] = None, limit: int = 30, **kwargs) -> Dict[str, Any]:
        def _fn(db: Session, user_id: int) -> Dict[str, Any]:
            docs = get_documents(db, user_id=user_id, subject_id=subject_id) if subject_id is not None else get_documents(db, user_id=user_id)
            return {
                "ok": True,
                "count": len(docs[:limit]),
                "materials": [
                    {
                        "id": d.id,
                        "filename": d.filename,
                        "subject_id": d.subject_id,
                        "unit_number": d.unit_number,
                        "total_pages": d.total_pages,
                        "chunk_count": d.total_chunks,
                        "status": getattr(d, "status", "INDEXED"),
                    }
                    for d in docs[:limit]
                ],
                "link": "/materials",
            }
        return _run_scoped(kwargs, _fn)


UTILITY_TOOLS: List[BaseTool] = [
    # Code Battle (4)
    GetCodeBattleCatalogTool(),
    StartCodeBattleTool(),
    GetCodeBattleHistoryTool(),
    GetCodeBattleLeaderboardTool(),
    # Code IDE (3)
    ListSavedProgramsTool(),
    SaveCodeProgramTool(),
    RunCodeIdeTool(),
    # Academic Calendar & Timetable (5)
    GetCalendarEventsTool(),
    AddCalendarEventTool(),
    DeleteCalendarEventTool(),
    AddTimetableSlotTool(),
    DeleteTimetableSlotTool(),
    # Scientific Calculator (1)
    ScientificCalculatorTool(),
    # Materials (1)
    ListStudyMaterialsTool(),
]
