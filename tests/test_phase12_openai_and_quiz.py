"""Phase 12 tests: OpenAI-primary provider routing and upgraded quiz generation."""
from __future__ import annotations

import json
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.security import create_access_token, hash_password
from database.database import get_db, init_db
from database.models import Subject, SyllabusTopic, User
from models.ai_provider import AIProviderManager, GeminiProvider, OpenAIProvider
from services import question_generator as qg


def _reset_circuits():
    mgr = AIProviderManager()
    mgr.gemini_circuit.reset()
    mgr.openai_circuit.reset()
    mgr.invalidate_telemetry_cache()
    return mgr


def test_openai_primary_generate_text_and_fallback(monkeypatch):
    mgr = _reset_circuits()
    monkeypatch.setenv("PREFERRED_PROVIDER", "openai")
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-key-1234567890")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaTestGeminiKey1234567890123456789012345")

    calls = []

    def fake_openai_gen(self, prompt, system_instruction="", temperature=0.3, max_tokens=2000, **kw):
        calls.append(("openai", max_tokens))
        return "Hello from OpenAI primary"

    def fake_gemini_gen(self, prompt, system_instruction="", temperature=0.3, max_tokens=2000, **kw):
        calls.append(("gemini", max_tokens))
        return "Hello from Gemini fallback"

    monkeypatch.setattr(OpenAIProvider, "generate_text", fake_openai_gen)
    monkeypatch.setattr(GeminiProvider, "generate_text", fake_gemini_gen)

    text, prov, model, is_fb = mgr.generate_text_with_resilience("Explain ACID", max_tokens=3000)
    assert prov == "OpenAI"
    assert text == "Hello from OpenAI primary"
    assert is_fb is False
    assert calls == [("openai", 3000)]

    # When OpenAI raises a transient error, Gemini must take over as fallback
    calls.clear()

    def failing_openai_gen(self, *args, **kwargs):
        calls.append(("openai_fail", 0))
        raise RuntimeError("503 temporary outage")

    monkeypatch.setattr(OpenAIProvider, "generate_text", failing_openai_gen)
    text, prov, model, is_fb = mgr.generate_text_with_resilience("Explain ACID")
    assert prov == "Gemini"
    assert text == "Hello from Gemini fallback"
    assert is_fb is True
    assert calls[0][0] == "openai_fail"
    assert calls[1][0] == "gemini"


def test_openai_primary_stream_fallback_to_gemini(monkeypatch):
    mgr = _reset_circuits()
    monkeypatch.setenv("PREFERRED_PROVIDER", "openai")
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-key-1234567890")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaTestGeminiKey1234567890123456789012345")

    def failing_openai_stream(self, *args, **kwargs):
        raise RuntimeError("401 invalid_api_key sk-secretvalue123456789012345")
        yield ""

    def ok_gemini_stream(self, *args, **kwargs):
        yield "Gemini "
        yield "rescue"

    monkeypatch.setattr(OpenAIProvider, "stream_text", failing_openai_stream)
    monkeypatch.setattr(GeminiProvider, "stream_text", ok_gemini_stream)

    events = list(mgr.stream_text_with_resilience("Explain BCNF"))
    assert events[0]["type"] == "provider_info"
    assert events[0]["provider"] == "OpenAI"
    switch_events = [e for e in events if e["type"] == "provider_switch"]
    assert len(switch_events) == 1
    assert switch_events[0]["from_provider"] == "OpenAI"
    assert switch_events[0]["to_provider"] == "Gemini"
    assert "sk-secretvalue" not in switch_events[0]["reason"]
    done = events[-1]
    assert done["type"] == "done"
    assert done["provider"] == "Gemini"
    assert mgr.openai_circuit.state == "OPEN"


def test_generate_questions_no_material_uses_llm_and_retries(monkeypatch):
    monkeypatch.setattr(qg, "llm_available", lambda: True)

    class _EmptyRetrieval:
        chunks = []

    monkeypatch.setattr(qg, "retrieve_chunks", lambda **kw: _EmptyRetrieval())

    recorded_calls = []

    def fake_call_llm(prompt, system="", allow_offline=True, max_tokens=2000, temperature=0.3, **kw):
        recorded_calls.append({
            "prompt": prompt,
            "allow_offline": allow_offline,
            "max_tokens": max_tokens,
        })
        if len(recorded_calls) == 1:
            return "not valid json {{{", "OpenAI (gpt-4o-mini)"
        payload = [
            {
                "question_type": "MCQ",
                "question_text": "Which normal form eliminates transitive dependency of non-prime attributes on candidate keys?",
                "options": ["1NF", "2NF", "3NF", "UNF"],
                "correct_answer": "C",
                "max_marks": 1,
                "difficulty": "medium",
                "topic_name": "Normalization",
                "explanation": "3NF removes transitive functional dependencies of non-prime attributes.",
            },
            {
                "question_type": "TRUE_FALSE",
                "question_text": "A primary key in a relational table may contain NULL values.",
                "options": ["True", "False"],
                "correct_answer": "False",
                "max_marks": 1,
                "difficulty": "easy",
                "topic_name": "Keys",
                "explanation": "Entity integrity forbids NULL values in any primary key attribute.",
            },
            {
                "question_type": "MCQ",
                "question_text": "True or False: DBMS is a core academic topic.",
                "options": ["DBMS is a core academic topic", "DBMS is unrelated to this subject", "Other", "None"],
                "correct_answer": "DBMS is a core academic topic",
                "max_marks": 1,
                "difficulty": "easy",
                "topic_name": "Junk",
                "explanation": "Should be filtered out.",
            },
        ]
        return f"```json\n{json.dumps(payload)}\n```", "OpenAI (gpt-4o-mini)"

    monkeypatch.setattr(qg, "call_llm", fake_call_llm)

    res = qg.generate_questions(
        count=2,
        question_types=["MCQ", "TRUE_FALSE"],
        difficulty="medium",
        subject_name="Database Management Systems",
        syllabus_topics=["Normalization", "Transactions", "Indexing"],
        topic_name=None,
    )
    assert res["grounded"] is False
    assert len(recorded_calls) == 2
    assert all(c["allow_offline"] is False for c in recorded_calls)
    assert all(c["max_tokens"] >= 2500 for c in recorded_calls)
    assert "Database Management Systems" in recorded_calls[0]["prompt"]
    assert "Normalization" in recorded_calls[0]["prompt"]

    qs = res["questions"]
    assert len(qs) == 2
    assert all("is a core academic topic" not in q["question_text"].lower() for q in qs)
    mcq = next(q for q in qs if q["question_type"] == "MCQ")
    assert mcq["correct_answer"] == "3NF"
    assert "3NF" in mcq["options"]
    assert len(mcq["options"]) == 4
    tf = next(q for q in qs if q["question_type"] == "TRUE_FALSE")
    assert tf["options"] == ["True", "False"]
    assert tf["correct_answer"] == "False"


def test_generate_questions_raises_when_offline(monkeypatch):
    monkeypatch.setattr(qg, "llm_available", lambda: False)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        qg.generate_questions(count=3, subject_name="Operating Systems")


def test_quiz_endpoint_returns_503_when_llm_unavailable_and_passes_subject(monkeypatch):
    init_db()
    client = TestClient(app)

    with get_db() as db:
        subj = db.query(Subject).filter(Subject.code == "CN999").first()
        if not subj:
            subj = Subject(name="Computer Networks", code="CN999", semester="Test", user_id=1)
            db.add(subj)
            db.flush()
            db.add(SyllabusTopic(subject_id=subj.id, unit_number=1, topic_name="OSI Model"))
            db.commit()
        subj_id = subj.id

    monkeypatch.setattr(qg, "llm_available", lambda: False)
    res_503 = client.post(
        "/api/v1/quizzes/generate",
        json={"subject_id": subj_id, "num_questions": 3, "difficulty": "medium", "exam_kind": "PRACTICE_QUIZ"},
    )
    assert res_503.status_code == 503
    assert "OPENAI_API_KEY" in res_503.json()["detail"]

    seen = {}

    def fake_gen(**kwargs):
        seen.update(kwargs)
        return {
            "grounded": False,
            "sources": [],
            "questions": [
                {
                    "question_type": "MCQ",
                    "question_text": "Which OSI layer handles logical addressing and routing?",
                    "options": ["Physical", "Data Link", "Network", "Transport"],
                    "correct_answer": "Network",
                    "max_marks": 1.0,
                    "difficulty": "medium",
                    "topic_name": "OSI Model",
                    "explanation": "Layer 3 (Network) handles IP addressing and routing.",
                }
            ],
        }

    from services import exam_service
    monkeypatch.setattr(exam_service, "generate_questions", fake_gen)
    res_ok = client.post(
        "/api/v1/quizzes/generate",
        json={
            "subject_id": subj_id,
            "num_questions": 1,
            "difficulty": "medium",
            "question_types": ["MCQ"],
            "exam_kind": "PRACTICE_QUIZ",
        },
    )
    assert res_ok.status_code == 200
    assert seen["subject_name"] == "Computer Networks"
    assert "OSI Model" in seen["syllabus_topics"]
    assert seen["question_types"] == ["MCQ"]
    data = res_ok.json()["data"]
    assert data["grounded"] is False

    # Clean up test attempt + subject
    with get_db() as db:
        from database.models import ExamAttempt
        db.query(ExamAttempt).filter(ExamAttempt.id == data["id"]).delete()
        s = db.query(Subject).filter(Subject.id == subj_id).first()
        if s:
            db.delete(s)
        db.commit()


def test_providers_configure_rejects_invalid_preferred_provider():
    init_db()
    client = TestClient(app)
    with get_db() as db:
        admin = db.query(User).filter(User.username == "phase12_admin").first()
        if not admin:
            admin = User(
                username="phase12_admin",
                email="phase12_admin@example.com",
                full_name="Phase 12 Admin",
                hashed_password=hash_password("StrongPass123!"),
                role="admin",
                is_active=True,
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)
        token = create_access_token({"sub": admin.username, "role": "admin"})

    try:
        res = client.post(
            "/api/v1/providers/configure",
            headers={"Authorization": f"Bearer {token}"},
            json={"preferred_provider": "invalid_engine"},
        )
        assert res.status_code == 400
    finally:
        with get_db() as db:
            u = db.query(User).filter(User.username == "phase12_admin").first()
            if u:
                db.delete(u)
                db.commit()


def test_preferred_provider_openai_beats_legacy_ai_provider_auto(monkeypatch):
    mgr = _reset_circuits()
    monkeypatch.setenv("AI_PROVIDER", "auto")
    monkeypatch.setenv("PREFERRED_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-key-1234567890")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaTestGeminiKey1234567890123456789012345")

    assert mgr._effective_choice() == "openai"
    assert mgr._resolve_provider_order() == ["openai", "gemini", "offline"]
    assert mgr.get_active_provider().get_model_name().startswith("OpenAI")


def test_user_settings_partial_provider_update_preserves_other_fields():
    init_db()
    client = TestClient(app)

    # Save full settings baseline
    res_init = client.put(
        "/api/v1/students/settings",
        json={
            "preferred_provider": "auto",
            "default_answer_style": "Detailed explanation",
            "default_difficulty": "hard",
            "preferred_session_minutes": 60,
            "weekly_study_hours": 14,
            "theme": "dark",
        },
    )
    assert res_init.status_code == 200

    # Partial update: switching only preferred_provider must NOT reset other preferences
    res_switch = client.put("/api/v1/students/settings", json={"preferred_provider": "gemini"})
    assert res_switch.status_code == 200
    data = res_switch.json()["data"]
    assert data["preferred_provider"] == "gemini"
    assert data["default_answer_style"] == "Detailed explanation"
    assert data["default_difficulty"] == "hard"
    assert data["weekly_study_hours"] == 14

    # Invalid value rejected
    res_bad = client.put("/api/v1/students/settings", json={"preferred_provider": "mystery"})
    assert res_bad.status_code == 400

    # Verify helper reads persisted per-user choice and explicit override wins
    from services.llm_client import get_user_preferred_provider
    with get_db() as db:
        assert get_user_preferred_provider(db, user_id=1) == "gemini"
        assert get_user_preferred_provider(db, user_id=1, explicit="openai") == "openai"
        assert get_user_preferred_provider(db, user_id=1, explicit="auto") is None

    # Restore baseline auto
    client.put("/api/v1/students/settings", json={"preferred_provider": "auto"})


def test_tutor_respects_user_preferred_provider(monkeypatch):
    _reset_circuits()
    monkeypatch.setenv("PREFERRED_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-key-1234567890")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaTestGeminiKey1234567890123456789012345")

    called = []
    monkeypatch.setattr(
        OpenAIProvider,
        "generate_text",
        lambda self, *a, **kw: (called.append("openai"), "OpenAI answer")[1],
    )
    monkeypatch.setattr(
        GeminiProvider,
        "generate_text",
        lambda self, *a, **kw: (called.append("gemini"), "Gemini answer")[1],
    )

    from services.tutor_service import get_tutor_response
    resp = get_tutor_response(query="Hi", preferred="gemini")
    assert called == ["gemini"]
    assert resp.model_used.startswith("Gemini")
