"""Phase 11: Semester Academic Calendar, Section Timetable, Multi-Student Isolation & PWA Tests."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import backend.main as main_mod
from backend.deps import get_db_session
from backend.security import create_access_token, hash_password
from database.crud import ensure_default_user
from database.database import Base
from database.models import User


@pytest.fixture
def cal_client(tmp_path):
    db_file = tmp_path / "phase11_calendar.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def set_pragmas(dbapi_connection, _connection_record):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

    Base.metadata.create_all(bind=engine)
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)

    def _override_db():
        db = TestSessionLocal()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    db = TestSessionLocal()
    try:
        ensure_default_user(db)
        db.add_all(
            [
                User(
                    username="vignan_student_a",
                    email="a@vignan.edu",
                    hashed_password=hash_password("PassA123!"),
                    full_name="Student A",
                    role="student",
                    is_active=True,
                ),
                User(
                    username="vignan_student_b",
                    email="b@vignan.edu",
                    hashed_password=hash_password("PassB123!"),
                    full_name="Student B",
                    role="student",
                    is_active=True,
                ),
            ]
        )
        db.commit()
    finally:
        db.close()

    main_mod.app.dependency_overrides[get_db_session] = _override_db
    main_mod.app.dependency_overrides[main_mod.get_db_session] = _override_db
    try:
        with TestClient(main_mod.app) as client:
            yield client
    finally:
        main_mod.app.dependency_overrides.clear()
        engine.dispose()


def test_calendar_events_crud_ics_and_isolation(cal_client):
    hdr_a = {"Authorization": f"Bearer {create_access_token({'sub': 'vignan_student_a'})}"}
    hdr_b = {"Authorization": f"Bearer {create_access_token({'sub': 'vignan_student_b'})}"}

    # Reject invalid date range
    bad = cal_client.post(
        "/api/v1/calendar/events",
        headers=hdr_a,
        json={
            "semester": "III-I Sem",
            "title": "Bad Range",
            "event_type": "EXAM",
            "start_date": "2027-02-15",
            "end_date": "2027-02-10",
        },
    )
    assert bad.status_code == 400

    # Create valid exam event for Student A
    create_res = cal_client.post(
        "/api/v1/calendar/events",
        headers=hdr_a,
        json={
            "semester": "III-I Sem",
            "title": "Mid-1 Examinations",
            "event_type": "EXAM",
            "start_date": "2027-02-10",
            "end_date": "2027-02-14",
            "notes": "Units 1 & 2",
        },
    )
    assert create_res.status_code == 200
    event_id = create_res.json()["data"]["id"]

    # Student B must NOT see, edit, or delete Student A's event
    assert cal_client.get("/api/v1/calendar/events", headers=hdr_b).json()["data"] == []
    assert cal_client.put(f"/api/v1/calendar/events/{event_id}", headers=hdr_b, json={"title": "Hacked"}).status_code == 404
    assert cal_client.delete(f"/api/v1/calendar/events/{event_id}", headers=hdr_b).status_code == 404

    # Export valid .ics with exclusive DTEND (2027-02-15)
    ics_res = cal_client.get("/api/v1/calendar/events/export-ics", headers=hdr_a)
    assert ics_res.status_code == 200
    assert "text/calendar" in ics_res.headers["content-type"]
    assert "SUMMARY:Mid-1 Examinations" in ics_res.text
    assert "DTEND;VALUE=DATE:20270215" in ics_res.text

    # Summary computes countdown correctly
    sum_res = cal_client.get(
        "/api/v1/calendar/summary",
        headers=hdr_a,
        params={"today_override": "2027-02-01"},
    )
    assert sum_res.status_code == 200
    next_exam = sum_res.json()["data"]["next_exam"]
    assert next_exam["title"] == "Mid-1 Examinations"
    assert next_exam["days_remaining"] == 9

    # Update & delete
    upd = cal_client.put(
        f"/api/v1/calendar/events/{event_id}",
        headers=hdr_a,
        json={"title": "Mid-1 Exams (Revised)"},
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["title"] == "Mid-1 Exams (Revised)"
    assert cal_client.delete(f"/api/v1/calendar/events/{event_id}", headers=hdr_a).status_code == 200


def test_timetable_crud_csv_import_and_summary(cal_client):
    hdr_a = {"Authorization": f"Bearer {create_access_token({'sub': 'vignan_student_a'})}"}
    hdr_b = {"Authorization": f"Bearer {create_access_token({'sub': 'vignan_student_b'})}"}

    # Reject invalid time range
    bad = cal_client.post(
        "/api/v1/calendar/timetable",
        headers=hdr_a,
        json={
            "semester": "III-I Sem",
            "section": "CSE-A",
            "day_of_week": "Monday",
            "period_number": 1,
            "start_time": "10:00",
            "end_time": "09:00",
            "subject_name": "Invalid",
            "slot_type": "LECTURE",
        },
    )
    assert bad.status_code == 400

    # Import CSV for section CSE-A
    csv_text = "\n".join([
        "day_of_week,period_number,start_time,end_time,subject_name,subject_code,faculty,room,slot_type,section,semester",
        "Mon,1,09:00,09:50,DBMS,CS301,Dr. Rao,A-204,LECTURE,CSE-A,III-I Sem",
        "Monday,2,09:50,10:40,Computer Networks,CS302,Prof. Devi,A-204,LECTURE,CSE-A,III-I Sem",
        "Tuesday,1,09:00,11:30,DBMS Lab,CS301L,Dr. Rao,Lab-1,LAB,CSE-A,III-I Sem",
    ])
    imp = cal_client.post(
        "/api/v1/calendar/timetable/import-csv",
        headers=hdr_a,
        json={
            "csv_text": csv_text,
            "default_semester": "III-I Sem",
            "default_section": "CSE-A",
            "replace_section": True,
        },
    )
    assert imp.status_code == 200
    assert imp.json()["data"]["imported_count"] == 3

    # Isolation check
    assert cal_client.get("/api/v1/calendar/timetable", headers=hdr_b).json()["data"] == []

    # Summary for a Monday date returns the 2 Monday periods sorted
    sum_mon = cal_client.get(
        "/api/v1/calendar/summary",
        headers=hdr_a,
        params={"today_override": "2027-02-01", "section": "CSE-A"},  # 2027-02-01 is Monday
    )
    assert sum_mon.status_code == 200
    classes = sum_mon.json()["data"]["today_classes"]
    assert len(classes) == 2
    assert classes[0]["subject_name"] == "DBMS"
    assert classes[1]["subject_name"] == "Computer Networks"


def test_pwa_manifest_and_service_worker_assets():
    from pathlib import Path
    import json

    pub = Path("frontend/public")
    manifest_path = pub / "manifest.webmanifest"
    sw_path = pub / "sw.js"
    assert manifest_path.exists()
    assert sw_path.exists()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["display"] == "standalone"
    assert manifest["short_name"]
    for icon in manifest["icons"]:
        icon_file = pub / icon["src"].lstrip("/")
        assert icon_file.exists(), f"Missing PWA icon {icon_file}"

    sw_code = sw_path.read_text(encoding="utf-8")
    assert "/api/" in sw_code  # Must exclude /api/ from caching


def test_calendar_and_timetable_file_import_csv_and_png(cal_client, monkeypatch):
    import backend.routers.calendar as cal_router

    hdr_a = {"Authorization": f"Bearer {create_access_token({'sub': 'vignan_student_a'})}"}

    # 1. Deterministic CSV upload for calendar events
    ev_csv = (
        "title,event_type,start_date,end_date,notes\n"
        "Semester Start,CLASSWORK,2027-01-05,2027-01-05,Opening day\n"
        "Mid-1 Exam,EXAM,2027-02-10,2027-02-12,Units 1-2\n"
    ).encode("utf-8")
    res_ev = cal_client.post(
        "/api/v1/calendar/events/import-file",
        headers=hdr_a,
        data={"semester": "III-I Sem", "replace_semester": "true"},
        files={"file": ("calendar.csv", ev_csv, "text/csv")},
    )
    assert res_ev.status_code == 200
    assert res_ev.json()["data"]["imported_count"] == 2

    # 2. Deterministic CSV upload for timetable
    tt_csv = (
        "day_of_week,period_number,start_time,end_time,subject_name,room,slot_type\n"
        "Mon,1,09:00,09:50,OS,A-101,LECTURE\n"
    ).encode("utf-8")
    res_tt = cal_client.post(
        "/api/v1/calendar/timetable/import-file",
        headers=hdr_a,
        data={"semester": "III-I Sem", "section": "CSE-B", "replace_section": "true"},
        files={"file": ("timetable.csv", tt_csv, "text/csv")},
    )
    assert res_tt.status_code == 200
    assert res_tt.json()["data"]["imported_count"] == 1

    # 3. Valid PNG image upload for timetable (mock AI Vision extraction)
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    monkeypatch.setattr(
        cal_router.AIProviderManager,
        "generate_text_with_resilience",
        lambda self, **kwargs: (
            '[{"day_of_week":"Wednesday","period_number":2,"start_time":"10:00","end_time":"10:50",'
            '"subject_name":"DBMS","subject_code":"CS301","faculty":"Dr. Rao","room":"A-204","slot_type":"LECTURE"}]',
            "Gemini",
            "mock",
            False,
        ),
    )
    res_img = cal_client.post(
        "/api/v1/calendar/timetable/import-file",
        headers=hdr_a,
        data={"semester": "III-I Sem", "section": "CSE-C", "replace_section": "false"},
        files={"file": ("timetable.png", png_bytes, "image/png")},
    )
    assert res_img.status_code == 200
    assert res_img.json()["data"]["imported_count"] == 1

    # 4. Forbidden executable file must be rejected
    bad_res = cal_client.post(
        "/api/v1/calendar/timetable/import-file",
        headers=hdr_a,
        data={"semester": "III-I Sem", "section": "CSE-C"},
        files={"file": ("bad.exe", b"MZ1234", "application/octet-stream")},
    )
    assert bad_res.status_code == 400


def test_timetable_pm_conversion_room_cleanup_and_phone_stripping(cal_client, monkeypatch):
    import backend.routers.calendar as cal_router

    hdr_a = {"Authorization": f"Bearer {create_access_token({'sub': 'vignan_student_a'})}"}
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    monkeypatch.setattr(
        cal_router.AIProviderManager,
        "generate_text_with_resilience",
        lambda self, **kwargs: (
            '[{"day_of_week":"Monday","period_number":3,"start_time":"12:15","end_time":"01:30",'
            '"subject_name":"BREAK","subject_code":"","faculty":"","room":"","slot_type":"BREAK"},'
            '{"day_of_week":"Monday","period_number":4,"start_time":"01:30","end_time":"03:00",'
            '"subject_name":"Statistical Foundation (P)","subject_code":"ST","faculty":"Dr. Faculty (9999999999)",'
            '"room":"Room: N318","slot_type":"P"}]',
            "Gemini",
            "mock",
            False,
        ),
    )
    res = cal_client.post(
        "/api/v1/calendar/timetable/import-file",
        headers=hdr_a,
        data={"semester": "Current Semester", "section": "II-14", "replace_section": "true"},
        files={"file": ("ii14.png", png_bytes, "image/png")},
    )
    assert res.status_code == 200
    assert res.json()["data"]["imported_count"] == 2

    slots = cal_client.get("/api/v1/calendar/timetable", headers=hdr_a, params={"section": "II-14"}).json()["data"]
    assert slots[0]["start_time"] == "12:15" and slots[0]["end_time"] == "13:30"
    assert slots[1]["start_time"] == "13:30" and slots[1]["end_time"] == "15:00"
    assert slots[1]["slot_type"] == "LAB"
    assert slots[1]["room"] == "N318"
    assert "9999999999" not in (slots[1]["faculty"] or "")


