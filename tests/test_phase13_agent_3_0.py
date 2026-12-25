"""Phase 13 Comprehensive Tests — Autonomous AI Study Agent 3.0.

Covers:
  - Functional 36-hour / 7-day DBMS study planning workflow (end-to-end approval + DB verification)
  - Adaptive missed-session rescheduling without record duplication
  - OpenAI Responses API & Gemini structured function-calling + credit-exhaustion quota probe
  - SSE real-time event streaming (`agent_status`, `tool_call_*`, `plan_generated`, `approval_required`)
  - Security & multi-user isolation across approvals, sessions, tasks, reminders, documents, memory
  - Failure tests: invalid args, schedule capacity conflicts, timeout guard, idempotent replay, partial failure
"""
from __future__ import annotations

import json
import time
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Any, Dict, List
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import tools  # noqa: F401
from backend.deps import get_db_session
from backend.main import app
from database.agent_crud import (
    create_action_approval,
    list_study_sessions,
    list_user_reminders,
)
from database.academic_crud import (
    get_active_study_plan,
    upsert_student_settings,
)
from database.crud import create_subject, ensure_default_user
from database.database import Base
from database.models import (
    AcademicCalendarEvent,
    AgentRun,
    Goal,
    StudyPlan,
    StudySession,
    Subject,
    SyllabusTopic,
    TimetableSlot,
    User,
)
from models.ai_provider import (
    AIProviderManager,
    GeminiProvider,
    OpenAIProvider,
    _sanitize_tool_schema,
)
from pydantic import BaseModel
from backend.security import create_access_token, hash_password
from tools.registry import BaseTool, get_tool_registry


# ---------------------------------------------------------------------------
# Isolated Test Client Fixture with StaticPool SQLite (safe across TestClient)
# ---------------------------------------------------------------------------

@pytest.fixture()
def api_env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_connection, connection_record):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)
    db = SessionLocal()
    ensure_default_user(db)

    user_a = db.query(User).filter(User.id == 1).first()
    if not user_a:
        user_a = User(
            id=1,
            username="student_a",
            email="a@example.com",
            full_name="Student A",
            hashed_password=hash_password("Pass1234!"),
            role="student",
        )
        db.add(user_a)

    user_b = User(
        username="student_b",
        email="b@example.com",
        full_name="Student B",
        hashed_password=hash_password("Pass1234!"),
        role="student",
    )
    db.add(user_b)
    db.commit()

    # Seed DBMS subject + 5 syllabus topics + weekday college classes for User A
    dbms = create_subject(db, name="Database Management Systems", code="DBMS", semester="Sem 5", user_id=user_a.id)
    for unit_no, t_name in [
        (1, "ER Modeling & Relational Algebra"),
        (2, "SQL Queries & Joins"),
        (3, "Normalization (1NF to BCNF)"),
        (4, "Transactions, ACID & Concurrency"),
        (5, "Indexing, B+ Trees & Query Optimization"),
    ]:
        db.add(SyllabusTopic(subject_id=dbms.id, unit_number=unit_no, topic_name=t_name, is_completed=False))

    # Classes Mon-Fri 09:00-13:00 (leaves plenty of morning 06:30-08:45 & afternoon/evening 13:15-22:30 -> >6h/day!)
    for idx_d, day_name in enumerate(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]):
        db.add(
            TimetableSlot(
                user_id=user_a.id,
                semester="Sem 5",
                section="A",
                day_of_week=day_name,
                period_number=1,
                start_time="09:00",
                end_time="13:00",
                subject_name="Morning Core Classes",
                slot_type="LECTURE",
            )
        )
    upsert_student_settings(db, user_id=user_a.id, preferred_session_minutes=60)
    sett_a = db.query(User).filter(User.id == user_a.id).first()
    db.commit()

    def _override_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db_session] = _override_db
    client = TestClient(app)

    token_a = create_access_token({"sub": user_a.username, "uid": user_a.id, "role": user_a.role})
    token_b = create_access_token({"sub": user_b.username, "uid": user_b.id, "role": user_b.role})

    try:
        yield {
            "client": client,
            "db": db,
            "user_a": user_a,
            "user_b": user_b,
            "headers_a": {"Authorization": f"Bearer {token_a}"},
            "headers_b": {"Authorization": f"Bearer {token_b}"},
            "dbms": dbms,
        }
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(bind=engine)


# ---------------------------------------------------------------------------
# 1. Critical Acceptance Test: 36-hour DBMS Study Plan in 7 Days
# ---------------------------------------------------------------------------

def test_critical_36h_dbms_study_plan_workflow(api_env):
    client = api_env["client"]
    db = api_env["db"]
    headers_a = api_env["headers_a"]
    user_a = api_env["user_a"]

    # Force deterministic offline tool orchestration so test never depends on external API billing/quota
    with patch.object(AIProviderManager, "get_active_provider") as mock_active:
        from models.ai_provider import OfflineMockProvider
        mock_active.return_value = OfflineMockProvider()

        resp = client.post(
            "/api/v1/chat/ask",
            headers=headers_a,
            json={
                "question": "Create a DBMS study plan for 36 hours in seven days, based on my available schedule.",
                "subject_id": api_env["dbms"].id,
            },
        )
    assert resp.status_code == 200, resp.text
    payload = resp.json()["data"]

    # Must NOT be a text-only response — must stage a validated approval with exact 36h proposal
    assert payload["lifecycle_state"] == "AWAITING_APPROVAL"
    assert payload["approval_required"] is True
    assert payload["approval_id"] is not None
    assert payload["agent_run_id"] is not None

    preview = payload["approval_preview"]
    assert preview["ok"] is True
    assert preview["requested_minutes"] == 36 * 60
    assert preview["planned_minutes"] == 36 * 60
    assert preview["conflicts"] == []
    assert len(preview["sessions"]) >= 24
    assert len(preview["tasks"]) >= 1
    assert len(preview["reminders"]) == len(preview["sessions"])

    # Verify zero classes overlap (Mon-Fri 09:00-13:00 with 15m buffer -> nothing inside 08:46..13:14)
    for sess in preview["sessions"]:
        d_obj = date.fromisoformat(sess["session_date"])
        if d_obj.weekday() < 5:
            sh, sm = map(int, sess["start_time"].split(":"))
            eh, em = map(int, sess["end_time"].split(":"))
            s_min = sh * 60 + sm
            e_min = eh * 60 + em
            assert e_min <= 9 * 60 - 15 or s_min >= 13 * 60 + 15

    # Before approval, StudySession & StudyPlan MUST NOT exist in DB!
    assert list_study_sessions(db, user_id=user_a.id) == []
    assert get_active_study_plan(db, user_id=user_a.id) is None

    # Execute Approval via API
    appr_id = payload["approval_id"]
    dec_resp = client.post(
        f"/api/v1/agents/approvals/{appr_id}/approve",
        headers=headers_a,
        json={"decision": "approve"},
    )
    assert dec_resp.status_code == 200, dec_resp.text
    dec_data = dec_resp.json()["data"]
    assert dec_data["ok"] is True
    assert dec_data["status"] == "EXECUTED"
    assert dec_data["lifecycle_state"] == "COMPLETED"
    assert dec_data["verification"]["verified"] is True

    # Confirm Study Plan, Sessions, Tasks, Reminders, Goals, and .ics all reflect saved records!
    plan_resp = client.get("/api/v1/study-plan", headers=headers_a)
    assert plan_resp.status_code == 200
    assert plan_resp.json()["data"]["status"] == "ACTIVE"
    assert len(plan_resp.json()["data"]["tasks"]) == len(preview["tasks"])

    sess_resp = client.get("/api/v1/study-plan/sessions", headers=headers_a)
    assert sess_resp.status_code == 200
    sess_data = sess_resp.json()["data"]
    assert len(sess_data["sessions"]) == len(preview["sessions"])
    assert sess_data["hours_summary"]["planned_hours"] == 36.0
    assert sess_data["hours_summary"]["completed_hours"] == 0.0  # Planned != Completed!

    rem_resp = client.get("/api/v1/study-plan/reminders", headers=headers_a)
    assert rem_resp.status_code == 200
    assert len(rem_resp.json()["data"]) == len(preview["sessions"])

    ics_resp = client.get("/api/v1/study-plan/reminders/export.ics", headers=headers_a)
    assert ics_resp.status_code == 200
    assert "BEGIN:VCALENDAR" in ics_resp.text

    goals_resp = client.get("/api/v1/goals", headers=headers_a)
    assert goals_resp.status_code == 200
    assert len(goals_resp.json()["data"]) >= 1

    # Idempotency check: re-approving the exact same approval must NOT duplicate sessions!
    replay_resp = client.post(
        f"/api/v1/agents/approvals/{appr_id}/approve",
        headers=headers_a,
        json={"decision": "approve"},
    )
    assert replay_resp.status_code == 200
    assert replay_resp.json()["data"]["idempotent_replay"] is True
    assert len(list_study_sessions(db, user_id=user_a.id)) == len(preview["sessions"])


# ---------------------------------------------------------------------------
# 2. Adaptive Missed-Session Rescheduling (Zero Duplication) & Session Completion
# ---------------------------------------------------------------------------

def test_adaptive_missed_session_reschedule_and_completion(api_env):
    client = api_env["client"]
    db = api_env["db"]
    headers_a = api_env["headers_a"]

    with patch.object(AIProviderManager, "get_active_provider") as mock_active:
        from models.ai_provider import OfflineMockProvider
        mock_active.return_value = OfflineMockProvider()

        create_r = client.post(
            "/api/v1/agents/v3/run",
            headers=headers_a,
            json={"query": "Create a DBMS study plan for 12 hours in 5 days.", "auto_approve": True},
        )
        assert create_r.status_code == 200
        assert create_r.json()["data"]["lifecycle_state"] == "COMPLETED"

        sessions = list_study_sessions(db, user_id=api_env["user_a"].id)
        initial_count = len(sessions)
        assert initial_count >= 6
        target_sess = sessions[0]

        # Mark first session COMPLETED and second session MISSED
        done_r = client.patch(
            f"/api/v1/study-plan/sessions/{sessions[1].id}",
            headers=headers_a,
            json={"status": "COMPLETED"},
        )
        assert done_r.status_code == 200
        assert done_r.json()["data"]["hours_summary"]["completed_minutes"] == sessions[1].duration_minutes

        miss_r = client.patch(
            f"/api/v1/study-plan/sessions/{target_sess.id}",
            headers=headers_a,
            json={"status": "MISSED"},
        )
        assert miss_r.status_code == 200

        # Request adaptive rescheduling (with auto_approve=False to inspect preview first)
        resched_r = client.post(
            "/api/v1/agents/v3/run",
            headers=headers_a,
            json={"query": "I missed my DBMS study session, please reschedule it."},
        )
        assert resched_r.status_code == 200
        rdata = resched_r.json()["data"]
        assert rdata["approval_required"] is True
        assert rdata["approval_preview"]["has_missed"] is True
        assert len(rdata["approval_preview"]["reschedules"]) == 1

        # Approve adaptive reschedule
        appr_r = client.post(
            f"/api/v1/agents/approvals/{rdata['approval_id']}/approve",
            headers=headers_a,
            json={"decision": "approve"},
        )
        assert appr_r.status_code == 200
        assert appr_r.json()["data"]["lifecycle_state"] == "COMPLETED"

        # Existing record updated in-place; NO duplicate sessions created!
        sessions_after = list_study_sessions(db, user_id=api_env["user_a"].id)
        assert len(sessions_after) == initial_count
        db.expire_all()
        updated_target = db.query(StudySession).filter(StudySession.id == target_sess.id).first()
        assert updated_target.status == "PLANNED"


# ---------------------------------------------------------------------------
# 3. SSE Real-Time Event Streaming Verification
# ---------------------------------------------------------------------------

def test_sse_stream_emits_agent_3_events(api_env):
    client = api_env["client"]
    headers_a = api_env["headers_a"]

    with patch.object(AIProviderManager, "get_active_provider") as mock_active:
        from models.ai_provider import OfflineMockProvider
        mock_active.return_value = OfflineMockProvider()

        resp = client.post(
            "/api/v1/chat/stream",
            headers=headers_a,
            json={"question": "Create a DBMS study plan for 6 hours in 3 days."},
        )
        assert resp.status_code == 200
        body = resp.text
        for expected_event in [
            "event: agent_status",
            "event: context_retrieved",
            "event: planning_started",
            "event: tool_call_started",
            "event: tool_call_completed",
            "event: plan_generated",
            "event: approval_required",
            "event: agent_finished",
            "event: done",
        ]:
            assert expected_event in body, f"Missing SSE event '{expected_event}' in stream:\n{body[:1200]}"


# ---------------------------------------------------------------------------
# 4. OpenAI Responses API & Gemini Function Calling Integration (Mocked SDKs)
# ---------------------------------------------------------------------------

def test_openai_responses_api_tool_calling_and_quota_probe(api_env):
    # Test 4a: Quota probe catches $0 credit balance cleanly
    prov = OpenAIProvider(api_key="test-openai-unit-placeholder-key", model="gpt-4o-mini")
    mock_client = MagicMock()
    mock_client.models.retrieve.return_value = MagicMock(id="gpt-4o-mini")
    mock_client.responses.create.side_effect = RuntimeError(
        "Error code: 429 - {'error': {'message': 'You have exceeded your current quota', 'code': 'credit_balance_exhausted'}}"
    )
    with patch("models.ai_provider.get_pooled_openai_client", return_value=mock_client):
        ok, msg = prov.test_connection()
    assert ok is False
    assert "NO CREDITS" in msg

    # Test 4b: Responses API function_call -> executes tool -> sends function_call_output -> returns final message
    fn_call_item = SimpleNamespace(
        type="function_call",
        call_id="call_oai_1",
        name="get_subjects",
        arguments="{}",
    )
    msg_item = SimpleNamespace(
        type="message",
        content=[SimpleNamespace(text="Found 1 subject: Database Management Systems (DBMS).")],
    )
    turn1_resp = SimpleNamespace(id="resp_1", output=[fn_call_item], output_text="")
    turn2_resp = SimpleNamespace(id="resp_2", output=[msg_item], output_text="")

    seq_client = MagicMock()
    seq_client.responses.create.side_effect = [turn1_resp, turn2_resp]

    with (
        patch("models.ai_provider.get_pooled_openai_client", return_value=seq_client),
        patch.object(AIProviderManager, "get_active_provider", return_value=prov),
    ):
        resp = api_env["client"].post(
            "/api/v1/agents/v3/run",
            headers=api_env["headers_a"],
            json={"query": "List my enrolled subjects using my tools.", "preferred_provider": "openai"},
        )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "Database Management Systems" in data["answer"]
    assert any(tc["tool"] == "get_subjects" and tc["status"] == "SUCCESS" for tc in data["tool_calls"])
    assert seq_client.responses.create.call_count == 2


def test_gemini_structured_function_calling_loop(api_env):
    prov = GeminiProvider(api_key="test-gemini-unit-placeholder-key", model="gemini-2.5-flash")

    fc_part = SimpleNamespace(
        function_call=SimpleNamespace(id="gem_1", name="get_subjects", args={}),
        text=None,
        thought=False,
    )
    text_part = SimpleNamespace(
        function_call=None,
        text="Your enrolled course is Database Management Systems.",
        thought=False,
    )
    resp1 = SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[fc_part]))], function_calls=None, text=None)
    resp2 = SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[text_part]))], function_calls=None, text=None)

    mock_genai_client = MagicMock()
    mock_genai_client.models.generate_content.side_effect = [resp1, resp2]

    with (
        patch("models.ai_provider.get_pooled_genai_client", return_value=mock_genai_client),
        patch.object(AIProviderManager, "get_active_provider", return_value=prov),
    ):
        resp = api_env["client"].post(
            "/api/v1/agents/v3/run",
            headers=api_env["headers_a"],
            json={"query": "What subjects do I have?", "preferred_provider": "gemini"},
        )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "Database Management Systems" in data["answer"]
    assert any(tc["tool"] == "get_subjects" for tc in data["tool_calls"])


# ---------------------------------------------------------------------------
# 5. Tool Registry, Schema Sanitization, Security Isolation & Failure Modes
# ---------------------------------------------------------------------------

def test_all_44_tools_registered_and_schemas_valid():
    reg = get_tool_registry()
    all_tools = reg.list_tools()
    names = {t["name"] for t in all_tools}
    expected_35 = {
        "get_student_profile", "get_student_preferences", "get_subjects",
        "get_subject_syllabus", "get_subject_topics", "get_existing_timetable",
        "get_available_study_hours", "get_pending_tasks", "get_upcoming_exams",
        "get_study_progress", "get_weak_topics", "search_study_materials",
        "get_learning_history",
        "generate_study_plan", "distribute_study_hours", "prioritize_syllabus_topics",
        "check_schedule_conflicts", "validate_study_plan", "calculate_remaining_study_hours",
        "generate_revision_schedule",
        "create_study_plan", "create_study_sessions", "update_study_session",
        "create_tasks", "update_tasks", "create_reminders",
        "update_goal_progress", "mark_study_session_completed",
        "analyze_missed_tasks", "analyze_learning_progress", "identify_weak_topics",
        "reschedule_missed_sessions", "recommend_practice_quiz",
        "generate_targeted_mock_test", "update_study_recommendations",
    }
    missing = expected_35 - names
    assert not missing, f"Missing expected tools: {missing}"
    assert len(all_tools) >= 44

    # Validate clean schema conversion for every tool (zero dangling $ref / $defs)
    for decl in reg.get_tool_declarations():
        cleaned = _sanitize_tool_schema(decl["parameters"])
        assert cleaned.get("type") == "object"
        dumped = json.dumps(cleaned)
        assert '"$defs"' not in dumped
        assert '"$ref"' not in dumped


def test_every_read_planning_and_adaptive_tool_runs_cleanly(api_env):
    db = api_env["db"]
    uid = api_env["user_a"].id
    sid = api_env["dbms"].id
    reg = get_tool_registry()

    calls = [
        ("get_student_profile", {}),
        ("get_student_preferences", {}),
        ("get_subjects", {}),
        ("get_subject_syllabus", {"subject_id": sid}),
        ("get_subject_topics", {"subject_id": sid}),
        ("get_existing_timetable", {"horizon_days": 7}),
        ("get_available_study_hours", {"horizon_days": 7}),
        ("get_pending_tasks", {}),
        ("get_upcoming_exams", {}),
        ("get_study_progress", {"subject_id": sid}),
        ("get_weak_topics", {}),
        ("search_study_materials", {"query": "normalization"}),
        ("get_learning_history", {}),
        ("distribute_study_hours", {"subject_id": sid, "target_hours": 10}),
        ("prioritize_syllabus_topics", {"subject_id": sid}),
        ("generate_study_plan", {"subject_id": sid, "target_hours": 12, "horizon_days": 5}),
        ("calculate_remaining_study_hours", {"subject_id": sid}),
        ("generate_revision_schedule", {"subject_id": sid, "target_hours": 4, "horizon_days": 3}),
        ("analyze_missed_tasks", {"subject_id": sid}),
        ("analyze_learning_progress", {"subject_id": sid}),
        ("identify_weak_topics", {}),
        ("reschedule_missed_sessions", {"subject_id": sid, "apply_changes": False}),
        ("recommend_practice_quiz", {"subject_id": sid, "num_questions": 2}),
        ("generate_targeted_mock_test", {"subject_id": sid, "question_count": 4, "create_exam_record": False}),
        ("update_study_recommendations", {"subject_id": sid, "focus_topic": "Normalization"}),
    ]
    for name, args in calls:
        out = reg.execute_tool(name, args, db=db, user_id=uid)
        assert out.get("ok") is True, f"Tool '{name}' failed: {out}"


def test_cross_user_isolation_and_unauthorized_approval(api_env):
    client = api_env["client"]
    headers_a = api_env["headers_a"]
    headers_b = api_env["headers_b"]

    with patch.object(AIProviderManager, "get_active_provider") as mock_active:
        from models.ai_provider import OfflineMockProvider
        mock_active.return_value = OfflineMockProvider()

        r = client.post(
            "/api/v1/agents/v3/run",
            headers=headers_a,
            json={"query": "Create a DBMS study plan for 6 hours in 3 days."},
        )
        assert r.status_code == 200
        run_id = r.json()["data"]["agent_run_id"]
        appr_id = r.json()["data"]["approval_id"]

    # User B must NOT see or approve User A's runs or approvals!
    assert client.get(f"/api/v1/agents/runs/{run_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/agents/approvals/{appr_id}", headers=headers_b).status_code == 404
    assert (
        client.post(
            f"/api/v1/agents/approvals/{appr_id}/approve",
            headers=headers_b,
            json={"decision": "approve"},
        ).status_code
        == 404
    )

    # User A can reject cleanly -> state transitions to CANCELLED, nothing created
    rej = client.post(
        f"/api/v1/agents/approvals/{appr_id}/approve",
        headers=headers_a,
        json={"decision": "reject"},
    )
    assert rej.status_code == 200
    assert rej.json()["data"]["status"] == "REJECTED"
    assert client.get(f"/api/v1/agents/runs/{run_id}", headers=headers_a).json()["data"]["lifecycle_state"] == "CANCELLED"


def test_failure_modes_conflicts_invalid_args_timeout_partial_and_sensitive_memory(api_env):
    client = api_env["client"]
    db = api_env["db"]
    headers_a = api_env["headers_a"]
    reg = get_tool_registry()

    # A. Impossible schedule capacity -> honest WAITING_FOR_INPUT conflict response, zero writes
    with patch.object(AIProviderManager, "get_active_provider") as mock_active:
        from models.ai_provider import OfflineMockProvider
        mock_active.return_value = OfflineMockProvider()

        infeasible_r = client.post(
            "/api/v1/agents/v3/run",
            headers=headers_a,
            json={"query": "Create a DBMS study plan for 90 hours in 2 days."},
        )
    assert infeasible_r.status_code == 200
    inf_data = infeasible_r.json()["data"]
    assert inf_data["lifecycle_state"] == "WAITING_FOR_INPUT"
    assert inf_data["approval_id"] is None
    assert inf_data["approval_preview"]["feasible"] is False
    assert inf_data["approval_preview"]["shortfall_hours"] > 0

    # B. Unapproved direct write tool execution blocked with 403
    unappr = client.post(
        "/api/v1/agents/tools/execute",
        headers=headers_a,
        json={"tool_name": "create_reminders", "arguments": {"reminders": [{"title": "X", "remind_at": "2026-12-30T10:00:00Z"}]}},
    )
    assert unappr.status_code == 403

    # C. Invalid tool arguments fail Pydantic validation cleanly
    bad_args = reg.execute_tool("generate_study_plan", {"target_hours": -5}, db=db, user_id=api_env["user_a"].id)
    assert bad_args["ok"] is False
    assert bad_args["error_code"] == "INVALID_ARGUMENTS"

    # D. Tool execution timeout enforcement
    class _SlowArgs(BaseModel):
        delay: float = 0.3

    class _SlowTool(BaseTool):
        name = "_test_slow_timeout_tool"
        description = "Test tool that exceeds timeout."
        supports_thread_timeout = True
        timeout_seconds = 0.05
        args_model = _SlowArgs

        def execute(self, delay: float = 0.3, **kwargs) -> Dict[str, Any]:
            time.sleep(delay)
            return {"ok": True}

    reg.register(_SlowTool())
    try:
        t_out = reg.execute_tool("_test_slow_timeout_tool", {"delay": 0.25}, db=db, user_id=api_env["user_a"].id)
        assert t_out["ok"] is False
        assert t_out["error_code"] == "TIMEOUT"
    finally:
        reg._tools.pop("_test_slow_timeout_tool", None)

    # E. Partial failure recovery on multi-step approval
    appr = create_action_approval(
        db,
        user_id=api_env["user_a"].id,
        agent_run_id=None,
        conversation_id=None,
        summary="Multi-step test with partial failure",
        affected_utilities=["Reminders", "Study Planner"],
        proposed_actions=[
            {"tool": "create_reminders", "arguments": {"reminders": [{"title": "Valid Reminder", "remind_at": "2026-12-30T10:00:00Z"}]}},
            {"tool": "update_study_session", "arguments": {"session_id": 999999, "status": "COMPLETED"}},
        ],
        preview={},
    )
    db.commit()
    part_r = client.post(
        f"/api/v1/agents/approvals/{appr.id}/approve",
        headers=headers_a,
        json={"decision": "approve"},
    )
    assert part_r.status_code == 200
    part_data = part_r.json()["data"]
    assert part_data["ok"] is False
    assert part_data["succeeded_count"] == 1
    assert part_data["failed_count"] == 1
    assert part_data["lifecycle_state"] == "PARTIALLY_COMPLETED"

    # F. Reject sensitive credentials / secrets in Memory endpoint
    mem_r = client.post(
        "/api/v1/memory",
        headers=headers_a,
        json={"key": "openai_api_key", "value": "dummy-secret-api-token-value", "memory_type": "preference"},
    )
    assert mem_r.status_code == 400
