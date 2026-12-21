"""Semester-wise Academic Calendar & Daily Section Timetable Router."""
from __future__ import annotations

import csv
import io
import json
import re
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.deps import get_db_session, get_optional_current_user
from backend.schemas import (
    ApiResponse,
    CalendarEventCreateRequest,
    CalendarEventResponse,
    CalendarEventUpdateRequest,
    CalendarSummaryResponse,
    TimetableCsvImportRequest,
    TimetableSlotCreateRequest,
    TimetableSlotResponse,
    TimetableSlotUpdateRequest,
)
from database.models import AcademicCalendarEvent, TimetableSlot, User
from models.ai_provider import AIProviderManager
from rag.document_loader import DocumentExtractionError, extract_text_from_file
from services.chat_attachment_service import (
    MAX_ATTACHED_TEXT_CHARS,
    MAX_SCANNED_PDF_INLINE_BYTES,
    validate_chat_attachment,
)

router = APIRouter(prefix="/api/v1/calendar", tags=["Academic Calendar & Timetable"])

ALLOWED_EVENT_TYPES = {"CLASSWORK", "EXAM", "HOLIDAY", "LAB", "DEADLINE", "EVENT"}
ALLOWED_SLOT_TYPES = {"LECTURE", "LAB", "TUTORIAL", "BREAK"}
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
WEEKDAY_MAP = {d.lower(): d for d in WEEKDAYS}
WEEKDAY_SHORT_MAP = {
    "mon": "Monday",
    "tue": "Tuesday",
    "tues": "Tuesday",
    "wed": "Wednesday",
    "thu": "Thursday",
    "thur": "Thursday",
    "thurs": "Thursday",
    "fri": "Friday",
    "sat": "Saturday",
}
_TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
_PHONE_RE = re.compile(r"\(\s*\+?\d[\d\s\-]{7,}\s*\)|\b\+?\d{10,13}\b")


def _normalize_college_time_pair(start_t: str, end_t: str) -> tuple[str, str]:
    """Converts unlabeled afternoon 12-hour college slots (01:00–06:59) to 24-hour PM."""
    sh, sm = map(int, start_t.split(":"))
    eh, em = map(int, end_t.split(":"))
    if 1 <= sh <= 6:
        sh += 12
    if 1 <= eh <= 6:
        eh += 12
    return f"{sh:02d}:{sm:02d}", f"{eh:02d}:{em:02d}"


def _clean_faculty_name(raw: Any) -> Optional[str]:
    """Strips embedded phone numbers from extracted faculty labels for privacy."""
    cleaned = _PHONE_RE.sub("", str(raw or ""))
    cleaned = re.sub(r"\s*,\s*,+", ", ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,;-")
    return cleaned[:120] or None


def _scope_user(query, column, user_id: int):
    if user_id == 1:
        return query.filter(or_(column == 1, column.is_(None)))
    return query.filter(column == user_id)


def _normalize_event_type(raw: Optional[str]) -> str:
    cleaned = (raw or "EVENT").strip().upper()
    if cleaned not in ALLOWED_EVENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid event_type. Allowed: {', '.join(sorted(ALLOWED_EVENT_TYPES))}.",
        )
    return cleaned


def _normalize_slot_type(raw: Optional[str]) -> str:
    cleaned = (raw or "LECTURE").strip().upper()
    if cleaned not in ALLOWED_SLOT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid slot_type. Allowed: {', '.join(sorted(ALLOWED_SLOT_TYPES))}.",
        )
    return cleaned


def _normalize_day(raw: Optional[str]) -> str:
    key = (raw or "").strip().lower()
    if key in WEEKDAY_MAP:
        return WEEKDAY_MAP[key]
    if key in WEEKDAY_SHORT_MAP:
        return WEEKDAY_SHORT_MAP[key]
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="day_of_week must be Monday through Saturday.",
    )


def _normalize_time(raw: Optional[str], field_name: str) -> str:
    text = (raw or "").strip()
    m = _TIME_RE.match(text)
    if not m:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_name} must be in 24-hour HH:MM format (e.g. 09:00 or 14:30).",
        )
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def _ics_escape(val: str) -> str:
    return (
        (val or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


# ============================================================================
# Semester Academic Calendar Endpoints
# ============================================================================

@router.get("/events", response_model=ApiResponse[List[CalendarEventResponse]])
def list_calendar_events(
    semester: Optional[str] = Query(None),
    event_type: Optional[str] = Query(None),
    db: Session = Depends(get_db_session),
    user: User = Depends(get_optional_current_user),
):
    q = _scope_user(db.query(AcademicCalendarEvent), AcademicCalendarEvent.user_id, user.id)
    if semester and semester.strip():
        q = q.filter(AcademicCalendarEvent.semester == semester.strip())
    if event_type and event_type.strip():
        q = q.filter(AcademicCalendarEvent.event_type == event_type.strip().upper())
    rows = q.order_by(AcademicCalendarEvent.start_date.asc(), AcademicCalendarEvent.id.asc()).all()
    return ApiResponse(success=True, data=[CalendarEventResponse.model_validate(r) for r in rows])


@router.post("/events", response_model=ApiResponse[CalendarEventResponse])
def create_calendar_event(
    req: CalendarEventCreateRequest,
    db: Session = Depends(get_db_session),
    user: User = Depends(get_optional_current_user),
):
    event_type = _normalize_event_type(req.event_type)
    end_date = req.end_date or req.start_date
    if end_date < req.start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="end_date cannot be earlier than start_date.",
        )

    event = AcademicCalendarEvent(
        user_id=user.id,
        semester=req.semester.strip(),
        title=req.title.strip(),
        event_type=event_type,
        start_date=req.start_date,
        end_date=end_date,
        notes=req.notes.strip() if req.notes and req.notes.strip() else None,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return ApiResponse(
        success=True,
        data=CalendarEventResponse.model_validate(event),
        message="Calendar event added.",
    )


@router.put("/events/{event_id}", response_model=ApiResponse[CalendarEventResponse])
def update_calendar_event(
    event_id: int,
    req: CalendarEventUpdateRequest,
    db: Session = Depends(get_db_session),
    user: User = Depends(get_optional_current_user),
):
    event = _scope_user(
        db.query(AcademicCalendarEvent).filter(AcademicCalendarEvent.id == event_id),
        AcademicCalendarEvent.user_id,
        user.id,
    ).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Calendar event not found.")

    if req.semester is not None:
        event.semester = req.semester.strip()
    if req.title is not None:
        event.title = req.title.strip()
    if req.event_type is not None:
        event.event_type = _normalize_event_type(req.event_type)
    if req.start_date is not None:
        event.start_date = req.start_date
    if req.end_date is not None:
        event.end_date = req.end_date
    if req.notes is not None:
        event.notes = req.notes.strip() or None

    final_end = event.end_date or event.start_date
    if final_end < event.start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="end_date cannot be earlier than start_date.",
        )

    db.commit()
    db.refresh(event)
    return ApiResponse(
        success=True,
        data=CalendarEventResponse.model_validate(event),
        message="Calendar event updated.",
    )


@router.delete("/events/{event_id}", response_model=ApiResponse[None])
def delete_calendar_event(
    event_id: int,
    db: Session = Depends(get_db_session),
    user: User = Depends(get_optional_current_user),
):
    event = _scope_user(
        db.query(AcademicCalendarEvent).filter(AcademicCalendarEvent.id == event_id),
        AcademicCalendarEvent.user_id,
        user.id,
    ).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Calendar event not found.")
    db.delete(event)
    db.commit()
    return ApiResponse(success=True, data=None, message="Calendar event deleted.")


def _extract_json_array(raw_text: str) -> List[Dict[str, Any]]:
    """Extracts a JSON list from an LLM response (handles ```json fences cleanly)."""
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return [x for x in parsed if isinstance(x, dict)]
    except Exception:
        pass
    match = re.search(r"\[[\s\S]*\]", cleaned)
    if match:
        parsed = json.loads(match.group(0))
        if isinstance(parsed, list):
            return [x for x in parsed if isinstance(x, dict)]
    raise ValueError("Could not parse structured JSON items from the uploaded file.")


def _prepare_file_inputs_for_ai(
    file_bytes: bytes, filename: str, kind: str, content_type: str
) -> tuple[str, List[Dict[str, Any]]]:
    """Extracts text from documents and builds multimodal media_parts for images/scanned PDFs."""
    ext = Path(filename).suffix.lower()
    if kind == "image":
        return "", [{"mime_type": content_type, "data": file_bytes}]

    extracted_text = ""
    media_parts: List[Dict[str, Any]] = []
    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
        tmp.write(file_bytes)
        tmp_path = Path(tmp.name)
    try:
        pages = extract_text_from_file(tmp_path, filename)
        extracted_text = "\n\n".join(str(p.get("text") or "").strip() for p in pages if str(p.get("text") or "").strip())
    except DocumentExtractionError:
        extracted_text = ""
    finally:
        tmp_path.unlink(missing_ok=True)

    # Scanned/image PDF fallback
    if ext == ".pdf" and len(extracted_text.strip()) < 40 and len(file_bytes) <= MAX_SCANNED_PDF_INLINE_BYTES:
        media_parts.append({"mime_type": "application/pdf", "data": file_bytes})

    return extracted_text[:MAX_ATTACHED_TEXT_CHARS], media_parts


def _parse_events_csv(csv_text: str, default_semester: str, user_id: int) -> List[AcademicCalendarEvent]:
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        return []
    out: List[AcademicCalendarEvent] = []
    for row in reader:
        norm = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k}
        title = norm.get("title") or norm.get("event") or norm.get("description")
        start_raw = norm.get("start_date") or norm.get("date") or norm.get("from")
        if not title or not start_raw:
            continue
        start_d = date.fromisoformat(start_raw[:10])
        end_raw = norm.get("end_date") or norm.get("to") or start_raw
        end_d = date.fromisoformat(end_raw[:10])
        if end_d < start_d:
            end_d = start_d
        ev_type_raw = (norm.get("event_type") or norm.get("type") or norm.get("category") or "EVENT").upper()
        ev_type = ev_type_raw if ev_type_raw in ALLOWED_EVENT_TYPES else "EVENT"
        out.append(
            AcademicCalendarEvent(
                user_id=user_id,
                semester=(norm.get("semester") or default_semester)[:60],
                title=title[:200],
                event_type=ev_type,
                start_date=start_d,
                end_date=end_d,
                notes=(norm.get("notes") or "") or None,
            )
        )
    return out


def _parse_iso_date_safe(raw: Any) -> Optional[date]:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except Exception:
        return None


@router.post("/events/import-file", response_model=ApiResponse[Dict[str, Any]])
async def import_calendar_events_file(
    file: UploadFile = File(...),
    semester: str = Form("Current Semester"),
    replace_semester: bool = Form(False),
    db: Session = Depends(get_db_session),
    user: User = Depends(get_optional_current_user),
):
    """Imports semester academic calendar events from PDF, CSV, TXT, DOCX, or image (PNG/JPG/WEBP/GIF)."""
    file_bytes = await file.read()
    filename = file.filename or "calendar.pdf"
    ok, err, kind, content_type = validate_chat_attachment(file_bytes, filename)
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)

    clean_semester = semester.strip() or "Current Semester"
    ext = Path(filename).suffix.lower()
    created: List[AcademicCalendarEvent] = []
    skipped = 0

    # Fast deterministic path for well-formed CSV files
    if ext == ".csv":
        try:
            csv_str = file_bytes.decode("utf-8-sig", errors="replace")
            created = _parse_events_csv(csv_str, clean_semester, user.id)
        except Exception:
            created = []

    if not created:
        extracted_text, media_parts = _prepare_file_inputs_for_ai(file_bytes, filename, kind, content_type)
        if not extracted_text.strip() and not media_parts:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No readable text or image content found in the uploaded file.",
            )
        prompt = (
            "Extract all academic calendar events from the provided file/image. "
            "Return ONLY a valid JSON array (no markdown commentary) where each item has:\n"
            '{"title": string, "event_type": "CLASSWORK"|"EXAM"|"HOLIDAY"|"LAB"|"DEADLINE"|"EVENT", '
            '"start_date": "YYYY-MM-DD", "end_date": "YYYY-MM-DD", "notes": string}\n'
            "Use exact dates shown in the document. If a single-day event, set end_date equal to start_date."
        )
        if extracted_text.strip():
            prompt += f"\n\nDOCUMENT TEXT:\n{extracted_text}"

        mgr = AIProviderManager()
        kwargs: Dict[str, Any] = {"media_parts": media_parts} if media_parts else {}
        ai_text, provider, _, is_fallback = mgr.generate_text_with_resilience(
            prompt=prompt,
            system_instruction="You extract structured academic calendar JSON arrays accurately. Never invent dates.",
            temperature=0.0,
            max_tokens=4000,
            **kwargs,
        )
        if is_fallback or provider == "Offline":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="AI extraction service is unavailable right now. Upload a CSV with columns title,event_type,start_date,end_date or check AI API key.",
            )
        try:
            items = _extract_json_array(ai_text)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Could not extract calendar events from '{filename}': {exc}",
            )

        for item in items[:200]:
            title = str(item.get("title") or "").strip()
            start_d = _parse_iso_date_safe(item.get("start_date"))
            if not title or not start_d:
                skipped += 1
                continue
            end_d = _parse_iso_date_safe(item.get("end_date")) or start_d
            if end_d < start_d:
                end_d = start_d
            raw_type = str(item.get("event_type") or "EVENT").strip().upper()
            ev_type = raw_type if raw_type in ALLOWED_EVENT_TYPES else "EVENT"
            created.append(
                AcademicCalendarEvent(
                    user_id=user.id,
                    semester=clean_semester[:60],
                    title=title[:200],
                    event_type=ev_type,
                    start_date=start_d,
                    end_date=end_d,
                    notes=str(item.get("notes") or "").strip() or None,
                )
            )

    if not created:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No valid calendar events could be extracted from this file.",
        )

    if replace_semester:
        _scope_user(
            db.query(AcademicCalendarEvent).filter(AcademicCalendarEvent.semester == clean_semester),
            AcademicCalendarEvent.user_id,
            user.id,
        ).delete(synchronize_session=False)

    db.add_all(created)
    db.commit()
    return ApiResponse(
        success=True,
        data={
            "imported_count": len(created),
            "skipped_count": skipped,
            "filename": Path(filename).name,
        },
        message=f"Imported {len(created)} calendar events from {Path(filename).name}.",
    )


@router.get("/events/export-ics")
def export_calendar_ics(
    semester: Optional[str] = Query(None),
    db: Session = Depends(get_db_session),
    user: User = Depends(get_optional_current_user),
):
    """Exports semester academic calendar events as RFC 5545 .ics (for Google/Apple Calendar)."""
    q = _scope_user(db.query(AcademicCalendarEvent), AcademicCalendarEvent.user_id, user.id)
    if semester and semester.strip():
        q = q.filter(AcademicCalendarEvent.semester == semester.strip())
    events = q.order_by(AcademicCalendarEvent.start_date.asc()).all()

    now_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//AI Student Copilot//Academic Calendar//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_ics_escape(semester or 'Academic Calendar')}",
    ]
    for ev in events:
        dt_start = ev.start_date.strftime("%Y%m%d")
        # RFC 5545 all-day DTEND is exclusive
        dt_end = ((ev.end_date or ev.start_date) + timedelta(days=1)).strftime("%Y%m%d")
        desc = f"{ev.semester} ({ev.event_type})"
        if ev.notes:
            desc += f" — {ev.notes}"
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:asip-cal-{ev.id}@ai-student-copilot.local",
            f"DTSTAMP:{now_stamp}",
            f"DTSTART;VALUE=DATE:{dt_start}",
            f"DTEND;VALUE=DATE:{dt_end}",
            f"SUMMARY:{_ics_escape(ev.title)}",
            f"CATEGORIES:{_ics_escape(ev.event_type)}",
            f"DESCRIPTION:{_ics_escape(desc)}",
            "END:VEVENT",
        ])
    lines.append("END:VCALENDAR")
    ics_body = "\r\n".join(lines) + "\r\n"

    return Response(
        content=ics_body,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="academic-calendar.ics"'},
    )


# ============================================================================
# Section Daily Timetable Endpoints
# ============================================================================

@router.get("/timetable", response_model=ApiResponse[List[TimetableSlotResponse]])
def list_timetable_slots(
    semester: Optional[str] = Query(None),
    section: Optional[str] = Query(None),
    day_of_week: Optional[str] = Query(None),
    db: Session = Depends(get_db_session),
    user: User = Depends(get_optional_current_user),
):
    q = _scope_user(db.query(TimetableSlot), TimetableSlot.user_id, user.id)
    if semester and semester.strip():
        q = q.filter(TimetableSlot.semester == semester.strip())
    if section and section.strip():
        q = q.filter(TimetableSlot.section == section.strip())
    if day_of_week and day_of_week.strip():
        q = q.filter(TimetableSlot.day_of_week == _normalize_day(day_of_week))

    rows = q.all()
    day_order = {d: i for i, d in enumerate(WEEKDAYS)}
    rows.sort(key=lambda r: (day_order.get(r.day_of_week, 99), r.start_time, r.period_number, r.id))
    return ApiResponse(success=True, data=[TimetableSlotResponse.model_validate(r) for r in rows])


@router.post("/timetable", response_model=ApiResponse[TimetableSlotResponse])
def create_timetable_slot(
    req: TimetableSlotCreateRequest,
    db: Session = Depends(get_db_session),
    user: User = Depends(get_optional_current_user),
):
    day = _normalize_day(req.day_of_week)
    start_t = _normalize_time(req.start_time, "start_time")
    end_t = _normalize_time(req.end_time, "end_time")
    if end_t <= start_t:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="end_time must be after start_time.",
        )

    slot = TimetableSlot(
        user_id=user.id,
        semester=req.semester.strip(),
        section=req.section.strip(),
        day_of_week=day,
        period_number=req.period_number,
        start_time=start_t,
        end_time=end_t,
        subject_name=req.subject_name.strip(),
        subject_code=req.subject_code.strip() if req.subject_code and req.subject_code.strip() else None,
        faculty=req.faculty.strip() if req.faculty and req.faculty.strip() else None,
        room=req.room.strip() if req.room and req.room.strip() else None,
        slot_type=_normalize_slot_type(req.slot_type),
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return ApiResponse(
        success=True,
        data=TimetableSlotResponse.model_validate(slot),
        message="Timetable period added.",
    )


@router.put("/timetable/{slot_id}", response_model=ApiResponse[TimetableSlotResponse])
def update_timetable_slot(
    slot_id: int,
    req: TimetableSlotUpdateRequest,
    db: Session = Depends(get_db_session),
    user: User = Depends(get_optional_current_user),
):
    slot = _scope_user(
        db.query(TimetableSlot).filter(TimetableSlot.id == slot_id),
        TimetableSlot.user_id,
        user.id,
    ).first()
    if not slot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Timetable period not found.")

    if req.semester is not None:
        slot.semester = req.semester.strip()
    if req.section is not None:
        slot.section = req.section.strip()
    if req.day_of_week is not None:
        slot.day_of_week = _normalize_day(req.day_of_week)
    if req.period_number is not None:
        slot.period_number = req.period_number
    if req.start_time is not None:
        slot.start_time = _normalize_time(req.start_time, "start_time")
    if req.end_time is not None:
        slot.end_time = _normalize_time(req.end_time, "end_time")
    if slot.end_time <= slot.start_time:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="end_time must be after start_time.",
        )
    if req.subject_name is not None:
        slot.subject_name = req.subject_name.strip()
    if req.subject_code is not None:
        slot.subject_code = req.subject_code.strip() or None
    if req.faculty is not None:
        slot.faculty = req.faculty.strip() or None
    if req.room is not None:
        slot.room = req.room.strip() or None
    if req.slot_type is not None:
        slot.slot_type = _normalize_slot_type(req.slot_type)

    db.commit()
    db.refresh(slot)
    return ApiResponse(
        success=True,
        data=TimetableSlotResponse.model_validate(slot),
        message="Timetable period updated.",
    )


@router.delete("/timetable/{slot_id}", response_model=ApiResponse[None])
def delete_timetable_slot(
    slot_id: int,
    db: Session = Depends(get_db_session),
    user: User = Depends(get_optional_current_user),
):
    slot = _scope_user(
        db.query(TimetableSlot).filter(TimetableSlot.id == slot_id),
        TimetableSlot.user_id,
        user.id,
    ).first()
    if not slot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Timetable period not found.")
    db.delete(slot)
    db.commit()
    return ApiResponse(success=True, data=None, message="Timetable period deleted.")


@router.post("/timetable/import-file", response_model=ApiResponse[Dict[str, Any]])
async def import_timetable_file(
    file: UploadFile = File(...),
    semester: str = Form("Current Semester"),
    section: str = Form("Section A"),
    replace_section: bool = Form(False),
    db: Session = Depends(get_db_session),
    user: User = Depends(get_optional_current_user),
):
    """Imports section timetable slots from PNG/JPG/WEBP/GIF images, PDF, CSV, TXT, or DOCX."""
    file_bytes = await file.read()
    filename = file.filename or "timetable.png"
    ok, err, kind, content_type = validate_chat_attachment(file_bytes, filename)
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)

    clean_semester = semester.strip() or "Current Semester"
    clean_section = section.strip() or "Section A"
    ext = Path(filename).suffix.lower()

    # Fast deterministic path for CSV timetable uploads
    if ext == ".csv":
        csv_str = file_bytes.decode("utf-8-sig", errors="replace")
        try:
            res = import_timetable_csv(
                TimetableCsvImportRequest(
                    csv_text=csv_str,
                    default_semester=clean_semester,
                    default_section=clean_section,
                    replace_section=replace_section,
                ),
                db=db,
                user=user,
            )
            if res.data:
                res.data["filename"] = Path(filename).name
            return res
        except HTTPException:
            pass

    extracted_text, media_parts = _prepare_file_inputs_for_ai(file_bytes, filename, kind, content_type)
    if not extracted_text.strip() and not media_parts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No readable text or image content found in the uploaded file.",
        )

    prompt = (
        "Extract every class period (Monday through Saturday) from this college section timetable image/document.\n"
        "Return ONLY a valid JSON array (no markdown fences or commentary). Each object must have:\n"
        '{"day_of_week": "Monday"|"Tuesday"|"Wednesday"|"Thursday"|"Friday"|"Saturday", '
        '"period_number": integer (1-12), "start_time": "HH:MM" (24-hour), "end_time": "HH:MM" (24-hour), '
        '"subject_name": string, "subject_code": string, "faculty": string, "room": string, '
        '"slot_type": "LECTURE"|"LAB"|"TUTORIAL"|"BREAK"}\n\n'
        "CRITICAL RULES FOR GRID TIMETABLES:\n"
        "1. Respect MERGED CELLS by tracing vertical borders strictly up to the time-header row: "
        "if a cell spans two or more header columns (e.g. from the left edge of 08:15-9:00 to the right edge of 9:00-9:45 = 08:15 to 09:45; "
        "or 10:00-10:45 + 10:45-11:30 = 10:00 to 11:30; or 10:00 through 12:15 = 10:00 to 12:15; or 01:30 through 03:00 = 13:30 to 15:00), "
        "emit ONE entry with the exact merged start_time and end_time. "
        "Pay special attention to the exact divider between 10:45-11:30 and 11:30-12:15 on every day row. "
        "If a right-most column (like Self-Learning/Projects) is merged vertically across all days, emit one entry per day.\n"
        "2. Unlabeled afternoon hours 01:00–06:59 are PM — ALWAYS convert to 24-hour time "
        "(e.g. 12:15-01:30 -> 12:15 to 13:30, 01:30-02:15 -> 13:30 to 14:15, 02:15-03:00 -> 14:15 to 15:00, 03:00-03:45 -> 15:00 to 15:45, 03:45-04:30 -> 15:45 to 16:30).\n"
        "3. Map type suffixes accurately: (L) = LECTURE, (T) = TUTORIAL, (P) = LAB, BREAK/LUNCH = BREAK.\n"
        "4. If a course legend / assigned faculty table appears below the grid, expand abbreviations (e.g. COA, DAA, WT, OS, ML, ST, AWS, DTEO) "
        "to their full course names and attach the matching faculty NAME(S). Keep the short code in subject_code. "
        "NEVER include phone numbers in faculty.\n"
        "5. Include rooms (e.g. N318, N316, N317) cleanly without the word 'Room:'."
    )
    if extracted_text.strip():
        prompt += f"\n\nDOCUMENT TEXT:\n{extracted_text}"

    mgr = AIProviderManager()
    kwargs: Dict[str, Any] = {"media_parts": media_parts} if media_parts else {}
    ai_text, provider, _, is_fallback = mgr.generate_text_with_resilience(
        prompt=prompt,
        system_instruction="You extract structured college timetable JSON arrays accurately from complex merged-cell grids and faculty legends.",
        temperature=0.0,
        max_tokens=6000,
        **kwargs,
    )
    if is_fallback or provider == "Offline":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI extraction service is unavailable right now. Upload a CSV file or check your AI API key.",
        )

    try:
        items = _extract_json_array(ai_text)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Could not extract timetable periods from '{filename}': {exc}",
        )

    created_slots: List[TimetableSlot] = []
    skipped = 0
    for item in items[:200]:
        try:
            day = _normalize_day(str(item.get("day_of_week") or ""))
            raw_start = _normalize_time(str(item.get("start_time") or ""), "start_time")
            raw_end = _normalize_time(str(item.get("end_time") or ""), "end_time")
            start_t, end_t = _normalize_college_time_pair(raw_start, raw_end)
            subject_name = str(item.get("subject_name") or "").strip()
            if not subject_name or end_t <= start_t:
                skipped += 1
                continue
            p_num = max(1, min(12, int(item.get("period_number") or 1)))
            raw_type = str(item.get("slot_type") or "LECTURE").strip().upper()
            if raw_type == "P":
                slot_type = "LAB"
            elif raw_type == "T":
                slot_type = "TUTORIAL"
            elif raw_type == "L":
                slot_type = "LECTURE"
            else:
                slot_type = raw_type if raw_type in ALLOWED_SLOT_TYPES else "LECTURE"
            room_val = re.sub(r"^room\s*:\s*", "", str(item.get("room") or "").strip(), flags=re.IGNORECASE)
            if room_val.upper() in {"N/A", "NA", "NONE", "-", "--", "NULL"}:
                room_val = ""
            created_slots.append(
                TimetableSlot(
                    user_id=user.id,
                    semester=clean_semester[:60],
                    section=clean_section[:40],
                    day_of_week=day,
                    period_number=p_num,
                    start_time=start_t,
                    end_time=end_t,
                    subject_name=subject_name[:150],
                    subject_code=str(item.get("subject_code") or "").strip()[:40] or None,
                    faculty=_clean_faculty_name(item.get("faculty")),
                    room=room_val[:80] or None,
                    slot_type=slot_type,
                )
            )
        except Exception:
            skipped += 1

    if not created_slots:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No valid timetable periods could be extracted from this file.",
        )

    if replace_section:
        _scope_user(
            db.query(TimetableSlot).filter(TimetableSlot.section == clean_section),
            TimetableSlot.user_id,
            user.id,
        ).delete(synchronize_session=False)

    db.add_all(created_slots)
    db.commit()
    return ApiResponse(
        success=True,
        data={
            "imported_count": len(created_slots),
            "skipped_count": skipped,
            "filename": Path(filename).name,
        },
        message=f"Imported {len(created_slots)} timetable periods from {Path(filename).name}.",
    )


@router.post("/timetable/import-csv", response_model=ApiResponse[Dict[str, Any]])
def import_timetable_csv(
    req: TimetableCsvImportRequest,
    db: Session = Depends(get_db_session),
    user: User = Depends(get_optional_current_user),
):
    """Imports section timetable rows from CSV text.

    Expected columns: day_of_week,period_number,start_time,end_time,subject_name,subject_code,faculty,room,slot_type,section,semester
    """
    reader = csv.DictReader(io.StringIO(req.csv_text.strip()))
    if not reader.fieldnames:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV header row is missing.")

    rows_raw = list(reader)
    if len(rows_raw) > 200:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Maximum 200 rows per import.")

    created_slots: List[TimetableSlot] = []
    errors: List[str] = []

    for idx, row in enumerate(rows_raw, start=2):
        norm = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k}
        if not any(norm.values()):
            continue
        try:
            day = _normalize_day(norm.get("day_of_week") or norm.get("day"))
            start_t = _normalize_time(norm.get("start_time") or norm.get("start"), "start_time")
            end_t = _normalize_time(norm.get("end_time") or norm.get("end"), "end_time")
            if end_t <= start_t:
                raise ValueError("end_time must be after start_time")
            subject_name = norm.get("subject_name") or norm.get("subject")
            if not subject_name:
                raise ValueError("subject_name is required")
            p_raw = norm.get("period_number") or norm.get("period") or "1"
            period_num = max(1, min(12, int(p_raw)))
            slot_type_raw = norm.get("slot_type") or norm.get("type") or "LECTURE"
            slot_type = _normalize_slot_type(slot_type_raw)

            created_slots.append(
                TimetableSlot(
                    user_id=user.id,
                    semester=norm.get("semester") or req.default_semester.strip(),
                    section=norm.get("section") or req.default_section.strip(),
                    day_of_week=day,
                    period_number=period_num,
                    start_time=start_t,
                    end_time=end_t,
                    subject_name=subject_name[:150],
                    subject_code=(norm.get("subject_code") or norm.get("code") or "")[:40] or None,
                    faculty=(norm.get("faculty") or "")[:120] or None,
                    room=(norm.get("room") or "")[:80] or None,
                    slot_type=slot_type,
                )
            )
        except HTTPException as exc:
            errors.append(f"Row {idx}: {exc.detail}")
        except Exception as exc:
            errors.append(f"Row {idx}: {exc}")

    if not created_slots:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No valid rows imported. {'; '.join(errors[:3])}" if errors else "No valid rows found.",
        )

    if req.replace_section:
        _scope_user(
            db.query(TimetableSlot).filter(TimetableSlot.section == req.default_section.strip()),
            TimetableSlot.user_id,
            user.id,
        ).delete(synchronize_session=False)

    db.add_all(created_slots)
    db.commit()
    return ApiResponse(
        success=True,
        data={"imported_count": len(created_slots), "skipped_count": len(errors), "errors": errors[:10]},
        message=f"Imported {len(created_slots)} timetable periods.",
    )


# ============================================================================
# Combined Summary Endpoint (powers Today Dashboard card)
# ============================================================================

@router.get("/summary", response_model=ApiResponse[CalendarSummaryResponse])
def get_calendar_summary(
    section: Optional[str] = Query(None),
    today_override: Optional[date] = Query(None, description="Optional ISO date for testing/timezone alignment"),
    db: Session = Depends(get_db_session),
    user: User = Depends(get_optional_current_user),
):
    today = today_override or date.today()
    today_day = today.strftime("%A")

    all_events = _scope_user(
        db.query(AcademicCalendarEvent), AcademicCalendarEvent.user_id, user.id
    ).order_by(AcademicCalendarEvent.start_date.asc(), AcademicCalendarEvent.id.asc()).all()

    all_slots = _scope_user(
        db.query(TimetableSlot), TimetableSlot.user_id, user.id
    ).all()

    semesters = sorted({*(e.semester for e in all_events), *(s.semester for s in all_slots)})
    sections = sorted({s.section for s in all_slots})

    upcoming = [e for e in all_events if (e.end_date or e.start_date) >= today]
    exam_candidates = [e for e in upcoming if e.event_type in {"EXAM", "DEADLINE", "LAB"}]
    next_exam_obj = exam_candidates[0] if exam_candidates else None
    next_exam_payload: Optional[Dict[str, Any]] = None
    if next_exam_obj:
        delta = (next_exam_obj.start_date - today).days
        next_exam_payload = {
            "id": next_exam_obj.id,
            "title": next_exam_obj.title,
            "event_type": next_exam_obj.event_type,
            "semester": next_exam_obj.semester,
            "start_date": next_exam_obj.start_date.isoformat(),
            "end_date": (next_exam_obj.end_date or next_exam_obj.start_date).isoformat(),
            "days_remaining": max(0, delta),
        }

    active_section = section.strip() if section and section.strip() else (sections[0] if sections else None)
    today_classes = [
        s for s in all_slots
        if s.day_of_week == today_day and (active_section is None or s.section == active_section)
    ]
    today_classes.sort(key=lambda r: (r.start_time, r.period_number, r.id))

    return ApiResponse(
        success=True,
        data=CalendarSummaryResponse(
            today_date=today,
            today_day=today_day,
            next_exam=next_exam_payload,
            upcoming_events=[CalendarEventResponse.model_validate(e) for e in upcoming[:5]],
            today_classes=[TimetableSlotResponse.model_validate(c) for c in today_classes],
            semesters=semesters,
            sections=sections,
        ),
    )
