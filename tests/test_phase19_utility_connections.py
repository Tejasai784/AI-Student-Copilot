"""Phase 19: Connected Utility Tools, Agent 3.0 Routing & Conversation Turn Handoff Tests."""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import tools  # noqa: F401
from database.crud import create_document, create_subject, ensure_default_user
from database.database import Base
from database.models import User
from models.ai_provider import ToolTurnResult
from services.agent_execution_service import run_agent_3_workflow, should_use_agent_workflow
from tools.registry import get_tool_registry


@pytest.fixture
def util_db(tmp_path):
    db_file = tmp_path / "phase19_utils.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        u1 = ensure_default_user(db)
        u2 = User(username="other_student", email="other@example.com", hashed_password="x", role="student")
        db.add(u2)
        db.commit()
        db.refresh(u1)
        db.refresh(u2)
        yield SessionLocal, u1.id, u2.id
    engine.dispose()


def test_all_utility_tools_registered():
    reg = get_tool_registry()
    names = {t["name"] for t in reg.list_tools()}
    expected = {
        "get_code_battle_catalog",
        "start_code_battle",
        "get_code_battle_history",
        "get_code_battle_leaderboard",
        "list_saved_programs",
        "save_code_program",
        "run_code_ide",
        "get_calendar_events",
        "add_calendar_event",
        "delete_calendar_event",
        "add_timetable_slot",
        "delete_timetable_slot",
        "scientific_calculator",
        "list_study_materials",
    }
    missing = expected - names
    assert not missing, f"Missing registered utility tools: {missing}"


def test_agent_workflow_routing_precision():
    # Utility requests MUST route to Agent 3.0
    assert should_use_agent_workflow("Show my Code Battle leaderboard") is True
    assert should_use_agent_workflow("Start a medium code battle in Python") is True
    assert should_use_agent_workflow("Save this code to my Code IDE") is True
    assert should_use_agent_workflow("List my saved programs") is True
    assert should_use_agent_workflow("Add an event to my calendar for DBMS exam") is True
    assert should_use_agent_workflow("Add a class to my timetable on Monday") is True
    assert should_use_agent_workflow("Show my uploaded materials") is True
    assert should_use_agent_workflow("Solve quadratic equation 1x^2 - 5x + 6 = 0") is True
    assert should_use_agent_workflow("Convert 255 from decimal to hex") is True

    # Pure AI Tutor learning/coding Q&A MUST stay in Tutor (NOT hijacked by Agent 3.0)
    assert should_use_agent_workflow("explain the pseudo code for binary search") is False
    assert should_use_agent_workflow("give the full code") is False
    assert should_use_agent_workflow("give the corrected code") is False
    assert should_use_agent_workflow("give the code for the circular queue") is False
    assert should_use_agent_workflow("explain this") is False


def test_code_battle_tools_and_approval_gate(util_db):
    SessionLocal, u1, _u2 = util_db
    reg = get_tool_registry()
    with SessionLocal() as db:
        cat = reg.execute_tool("get_code_battle_catalog", {}, db=db, user_id=u1)
        assert cat["ok"] is True
        assert cat["total_problems"] >= 50
        assert "python" in cat["languages"]

        # Approval gate blocks unapproved write
        blocked = reg.execute_tool(
            "start_code_battle",
            {"num_problems": 2, "difficulty": "low", "language": "python"},
            db=db,
            user_id=u1,
            enforce_approval_gate=True,
            approved=False,
        )
        assert blocked["ok"] is False
        assert blocked["error_code"] == "APPROVAL_REQUIRED"

        # Approved execution creates attempt cleanly inside savepoint (no commit error!)
        started = reg.execute_tool(
            "start_code_battle",
            {"num_problems": 2, "difficulty": "low", "language": "python"},
            db=db,
            user_id=u1,
            enforce_approval_gate=True,
            approved=True,
        )
        db.commit()
        assert started["ok"] is True
        assert started["attempt_id"] > 0
        assert len(started["problems"]) == 2
        assert started["link"] == "/code_battle"

        hist = reg.execute_tool("get_code_battle_history", {"limit": 5}, db=db, user_id=u1)
        assert hist["ok"] is True
        assert any(a["id"] == started["attempt_id"] for a in hist["attempts"])

        lb = reg.execute_tool("get_code_battle_leaderboard", {"limit": 5}, db=db, user_id=u1)
        assert lb["ok"] is True


def test_code_ide_tools_and_user_isolation(util_db):
    SessionLocal, u1, u2 = util_db
    reg = get_tool_registry()
    with SessionLocal() as db:
        saved = reg.execute_tool(
            "save_code_program",
            {"title": "Binary Search Demo", "language": "python", "code": "print('found')"},
            db=db,
            user_id=u1,
            enforce_approval_gate=True,
            approved=True,
        )
        db.commit()
        assert saved["ok"] is True
        assert saved["program_id"] > 0

        list_u1 = reg.execute_tool("list_saved_programs", {}, db=db, user_id=u1)
        list_u2 = reg.execute_tool("list_saved_programs", {}, db=db, user_id=u2)
        assert list_u1["count"] == 1
        assert list_u2["count"] == 0

        sql_res = reg.execute_tool(
            "run_code_ide",
            {
                "language": "sql",
                "code": "CREATE TABLE s(id INT, name TEXT); INSERT INTO s VALUES (1, 'Asha'); SELECT * FROM s;",
            },
            db=db,
            user_id=u1,
        )
        assert sql_res["ok"] is True
        assert "Asha" in sql_res["stdout"]


def test_calendar_timetable_and_materials_isolation(util_db):
    SessionLocal, u1, u2 = util_db
    reg = get_tool_registry()
    with SessionLocal() as db:
        ev = reg.execute_tool(
            "add_calendar_event",
            {"title": "DBMS Mid Exam", "event_type": "EXAM", "start_date": "2027-01-20"},
            db=db,
            user_id=u1,
            enforce_approval_gate=True,
            approved=True,
        )
        db.commit()
        assert ev["ok"] is True
        ev_id = ev["event_id"]

        assert reg.execute_tool("get_calendar_events", {}, db=db, user_id=u1)["count"] == 1
        assert reg.execute_tool("get_calendar_events", {}, db=db, user_id=u2)["count"] == 0
        # Cross-user delete must fail
        deny = reg.execute_tool("delete_calendar_event", {"record_id": ev_id}, db=db, user_id=u2, enforce_approval_gate=True, approved=True)
        assert deny["ok"] is False
        # Owner delete succeeds
        ok_del = reg.execute_tool("delete_calendar_event", {"record_id": ev_id}, db=db, user_id=u1, enforce_approval_gate=True, approved=True)
        db.commit()
        assert ok_del["ok"] is True

        slot = reg.execute_tool(
            "add_timetable_slot",
            {"day_of_week": "Monday", "start_time": "09:00", "end_time": "09:50", "subject_name": "DBMS"},
            db=db,
            user_id=u1,
            enforce_approval_gate=True,
            approved=True,
        )
        db.commit()
        assert slot["ok"] is True
        slot_id = slot["slot_id"]
        assert reg.execute_tool("delete_timetable_slot", {"record_id": slot_id}, db=db, user_id=u2, enforce_approval_gate=True, approved=True)["ok"] is False
        assert reg.execute_tool("delete_timetable_slot", {"record_id": slot_id}, db=db, user_id=u1, enforce_approval_gate=True, approved=True)["ok"] is True
        db.commit()

        subj = create_subject(db, name="DBMS", code="CS201", semester="Sem 4", user_id=u1)
        doc = create_document(db, filename="dbms_notes.pdf", stored_filename="u1_dbms_notes.pdf", file_path="/tmp/dbms.pdf", file_size=1234, subject_id=subj.id)
        doc.user_id = u1
        db.commit()
        m1 = reg.execute_tool("list_study_materials", {}, db=db, user_id=u1)
        m2 = reg.execute_tool("list_study_materials", {}, db=db, user_id=u2)
        assert m1["count"] == 1
        assert m1["materials"][0]["filename"] == "dbms_notes.pdf"
        assert m2["count"] == 0


def test_scientific_calculator_engineering_operations():
    reg = get_tool_registry()
    r_trig = reg.execute_tool("scientific_calculator", {"operation": "eval", "expression": "sin(30) + nCr(5,2) + factorial(4)", "angle_mode": "DEG"})
    assert r_trig["ok"] is True
    assert abs(r_trig["result"] - 34.5) < 1e-6

    r_lin = reg.execute_tool("scientific_calculator", {"operation": "linear", "coefficients": [2, -8]})
    assert r_lin["ok"] is True and r_lin["roots"] == [4.0]

    r_quad = reg.execute_tool("scientific_calculator", {"operation": "quadratic", "coefficients": [1, -5, 6]})
    assert r_quad["ok"] is True and sorted(r_quad["roots"]) == [2.0, 3.0]

    r_cquad = reg.execute_tool("scientific_calculator", {"operation": "quadratic", "coefficients": [1, 0, 1]})
    assert r_cquad["ok"] is True and r_cquad["is_complex"] is True

    r_det = reg.execute_tool("scientific_calculator", {"operation": "matrix_det", "matrix_a": [[1, 2], [3, 4]]})
    assert r_det["ok"] is True and r_det["determinant"] == -2.0

    r_inv = reg.execute_tool("scientific_calculator", {"operation": "matrix_inv", "matrix_a": [[4, 7], [2, 6]]})
    assert r_inv["ok"] is True and r_inv["result"] == [[0.6, -0.7], [-0.2, 0.4]]

    r_mul = reg.execute_tool("scientific_calculator", {"operation": "matrix_mul", "matrix_a": [[1, 2]], "matrix_b": [[3], [4]]})
    assert r_mul["ok"] is True and r_mul["result"] == [[11.0]]

    r_stats = reg.execute_tool("scientific_calculator", {"operation": "stats", "values": [2, 4, 4, 4, 5, 5, 7, 9]})
    assert r_stats["ok"] is True and r_stats["mean"] == 5.0 and r_stats["population_std"] == 2.0

    r_base = reg.execute_tool("scientific_calculator", {"operation": "base_convert", "value": "255", "from_base": 10, "to_base": 16})
    assert r_base["ok"] is True and r_base["result"] == "FF"

    # Security: arbitrary code / import rejected cleanly
    r_bad = reg.execute_tool("scientific_calculator", {"operation": "eval", "expression": "__import__('os').system('echo hi')"})
    assert r_bad["ok"] is False


def test_agent_v3_forwards_conversation_turns(util_db, monkeypatch):
    SessionLocal, u1, _u2 = util_db
    seen_messages = []

    def _fake_tool_turn(self, messages, tools, system_instruction="", **kwargs):
        seen_messages.append(messages)
        return ToolTurnResult(text="Ready to save your Binary Search code.", model="gemini-3.5-flash", provider="gemini")

    monkeypatch.setattr("models.ai_provider.AIProviderManager.generate_tool_turn", _fake_tool_turn)
    monkeypatch.setattr("models.ai_provider.AIProviderManager.get_active_provider", lambda self, preferred=None: type("_P", (), {"get_model_name": lambda s: "Gemini (test)"})())

    with SessionLocal() as db:
        out = run_agent_3_workflow(
            db,
            user_id=u1,
            query="save this code to my Code IDE",
            conversation_turns=[
                {"role": "user", "content": "explain the pseudo code for binary search"},
                {"role": "assistant", "content": "```python\ndef binary_search(a, x): return -1\n```"},
            ],
        )
    assert out["lifecycle_state"] == "COMPLETED"
    assert len(seen_messages) == 1
    assert len(seen_messages[0]) == 3
    assert "binary search" in seen_messages[0][0]["content"].lower()
    assert "def binary_search" in seen_messages[0][1]["content"]
    assert "save this code to my Code IDE" in seen_messages[0][2]["content"]
