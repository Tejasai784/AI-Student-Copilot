"""Phase 8: Comprehensive tests for PostgreSQL/SQLite persistence, Hybrid RAG,
Analytics/Quiz bugfixes, and Voice Assistant Speech API.
"""
from __future__ import annotations

import json
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.main import app
from backend.deps import get_db_session
from database.database import Base, normalize_database_url, get_database_engine_label
from database.crud import ensure_default_user
from database.models import DocumentChunk
from rag.embeddings import GeminiEmbeddingGenerator, LocalSemanticEmbeddingGenerator
from rag.vector_store import LocalVectorStore, get_vector_store
import services.question_generator as qg
import services.evaluation_service as eval_svc
import services.document_service as doc_svc
import rag.retriever as retriever_mod


@pytest.fixture
def isolated_client(tmp_path):
    """Creates an isolated file-backed SQLite DB + TestClient overriding get_db_session."""
    db_file = tmp_path / "phase8_test.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def set_pragmas(dbapi_connection, connection_record):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=15000")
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

    seed_db = TestSessionLocal()
    try:
        ensure_default_user(seed_db)
        seed_db.commit()
    finally:
        seed_db.close()

    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            yield client, TestSessionLocal
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_database_url_normalization_and_engine_labels():
    from database.database import build_engine_kwargs, sync_users_sequence
    from unittest.mock import MagicMock

    assert (
        normalize_database_url("postgres://user:pass@db.example.com:5432/asip")
        == "postgresql+psycopg://user:pass@db.example.com:5432/asip"
    )
    assert (
        normalize_database_url('"postgresql://user:pass@ep-demo.aws.neon.tech/neondb?sslmode=require"')
        == "postgresql+psycopg://user:pass@ep-demo.aws.neon.tech/neondb?sslmode=require"
    )
    assert (
        normalize_database_url("postgresql://user:pass@db.example.com:5432/asip")
        == "postgresql+psycopg://user:pass@db.example.com:5432/asip"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:pass@db.example.com:5432/asip")
        == "postgresql+psycopg://user:pass@db.example.com:5432/asip"
    )
    pg_kwargs = build_engine_kwargs("postgresql+psycopg://user:pass@ep-demo-pooler.neon.tech/neondb?sslmode=require")
    assert pg_kwargs["pool_pre_ping"] is True
    assert pg_kwargs["pool_size"] == 5
    assert pg_kwargs["pool_recycle"] == 300
    assert pg_kwargs["connect_args"] == {"prepare_threshold": None}

    # Verify sync_users_sequence executes setval on PostgreSQL and is a no-op on SQLite
    pg_db = MagicMock()
    pg_db.get_bind.return_value.dialect.name = "postgresql"
    sync_users_sequence(pg_db)
    assert pg_db.execute.call_count == 1
    assert "pg_get_serial_sequence" in str(pg_db.execute.call_args[0][0])

    sqlite_db = MagicMock()
    sqlite_db.get_bind.return_value.dialect.name = "sqlite"
    sync_users_sequence(sqlite_db)
    assert sqlite_db.execute.call_count == 0

    label = get_database_engine_label()
    assert label in {"SQLite 3 (WAL mode)", "PostgreSQL (Pooled)", "SQL Relational Engine"}


def test_vector_store_mixed_dimensions_and_hybrid_search(tmp_path):
    store = LocalVectorStore(store_dir=tmp_path / "vs")
    store.add_chunks(
        [
            {
                "vector_id": "v_old_1",
                "document_id": 10,
                "document_name": "algorithms.pdf",
                "subject_id": 1,
                "unit_number": 1,
                "topic_name": "Graph Theory",
                "page_number": 4,
                "chunk_index": 0,
                "content": "Bellman-Ford computes shortest paths and detects negative weight cycles.",
                "char_count": 72,
                "user_id": 1,
                "embedding": [1.0, 0.0, 0.0, 0.0],
            }
        ]
    )
    # Append higher-dimensional vector (must zero-pad without crashing np.vstack)
    store.add_chunks(
        [
            {
                "vector_id": "v_new_2",
                "document_id": 11,
                "document_name": "databases.pdf",
                "subject_id": 1,
                "unit_number": 2,
                "topic_name": "ACID",
                "page_number": 9,
                "chunk_index": 0,
                "content": "Database transactions enforce Atomicity, Consistency, Isolation, Durability.",
                "char_count": 75,
                "user_id": 1,
                "embedding": [0.1, 0.9, 0.1, 0.0, 0.2, 0.4, 0.0, 0.0],
            }
        ]
    )
    assert store.count() == 2

    # Query with 8-dim vector + lexical query_text: even across mixed vector dims, no crash and relevant ranking works
    results = store.search(
        query_embedding=[1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        top_k=2,
        filter_subject_id=1,
        filter_user_id=1,
        query_text="Bellman-Ford negative weight cycles",
    )
    assert len(results) == 2
    assert results[0]["vector_id"] == "v_old_1"


def test_gemini_embedding_generator_with_mock_and_fallback():
    gen = GeminiEmbeddingGenerator(api_key="dummy-key", model="gemini-embedding-001")

    fake_client = SimpleNamespace(
        models=SimpleNamespace(
            embed_content=lambda model, contents: SimpleNamespace(
                embeddings=[
                    SimpleNamespace(values=[0.5, 0.5, 0.5, 0.5])
                    for _ in (contents if isinstance(contents, list) else [contents])
                ]
            )
        )
    )
    gen._client = fake_client

    v = gen.embed_text("B-Tree indexing in PostgreSQL")
    assert v == [0.5, 0.5, 0.5, 0.5]

    batch = gen.embed_batch(["chunk one", "chunk two"])
    assert len(batch) == 2
    assert batch[0] == [0.5, 0.5, 0.5, 0.5]

    # Simulate API failure -> seamless fallback to local embeddings
    def _boom(*args, **kwargs):
        raise RuntimeError("Simulated quota failure")

    gen._client = SimpleNamespace(models=SimpleNamespace(embed_content=_boom))
    fallback_vec = gen.embed_text("B-Tree indexing")
    assert len(fallback_vec) == len(LocalSemanticEmbeddingGenerator().embed_text("B-Tree indexing"))


def test_rag_text_note_upload_db_hydration_and_citations(isolated_client, monkeypatch):
    client, SessionLocal = isolated_client
    local_embedder = LocalSemanticEmbeddingGenerator()
    monkeypatch.setattr(doc_svc, "get_embedding_generator", lambda: local_embedder)
    monkeypatch.setattr(retriever_mod, "get_embedding_generator", lambda: local_embedder)

    # Upload pasted notes WITHOUT creating a subject beforehand -> auto-creates General Studies
    resp = client.post(
        "/api/v1/documents/upload-text",
        json={
            "title": "PostgreSQL MVCC Notes",
            "content": (
                "PostgreSQL implements Multiversion Concurrency Control (MVCC) so readers never block writers "
                "and writers never block readers during concurrent transactions."
            ),
            "topic_name": "Concurrency Control",
            "unit_number": 4,
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["success"] is True
    doc_data = payload["data"]
    assert doc_data["status"] == "READY"
    assert doc_data["total_chunks"] >= 1

    # Confirm embedding_json is persisted in SQL DB
    with SessionLocal() as db:
        chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_data["id"]).all()
        assert len(chunks) >= 1
        assert chunks[0].embedding_json is not None
        parsed_vec = json.loads(chunks[0].embedding_json)
        assert isinstance(parsed_vec, list) and len(parsed_vec) == len(local_embedder.embed_text("test"))

    # Wipe in-memory vector store to simulate cold server restart
    v_store = get_vector_store()
    v_store.clear()
    assert v_store.count() == 0

    # Searching immediately auto-hydrates from SQL DB and populates document_name & similarity_score
    search_resp = client.get("/api/v1/documents/search", params={"query": "MVCC concurrency transactions"})
    assert search_resp.status_code == 200
    s_data = search_resp.json()["data"]
    assert s_data["total_results"] >= 1
    first_chunk = s_data["chunks"][0]
    assert "PostgreSQL_MVCC_Notes" in first_chunk["document_name"]
    assert isinstance(first_chunk["similarity_score"], float)
    assert s_data["citations"][0]["document_name"] == first_chunk["document_name"]


def test_seed_default_subjects_idempotent(isolated_client):
    client, _ = isolated_client
    r1 = client.post("/api/v1/subjects/seed-defaults")
    assert r1.status_code == 200
    subs1 = r1.json()["data"]
    codes = {s["code"] for s in subs1}
    assert {"CS302", "CS303", "CS304"}.issubset(codes)

    r2 = client.post("/api/v1/subjects/seed-defaults")
    assert r2.status_code == 200
    assert len(r2.json()["data"]) == len(subs1)


def test_quiz_true_false_options_list_eval_and_analytics_scaling(isolated_client, monkeypatch):
    client, SessionLocal = isolated_client

    # Seed subjects and pick first subject
    seed_resp = client.post("/api/v1/subjects/seed-defaults")
    subj_id = seed_resp.json()["data"][0]["id"]

    # Force mocked LLM questions (including TRUE_FALSE with empty options from LLM)
    mock_questions = json.dumps([
        {
            "question_type": "TRUE_FALSE",
            "question_text": "Python dictionaries preserve insertion order since Python 3.7.",
            "options": [],
            "correct_answer": "True",
            "explanation": "Standard dict preserves insertion order.",
            "difficulty": "easy",
            "topic_name": "Dictionaries",
            "max_marks": 1.0,
        },
        {
            "question_type": "SHORT",
            "question_text": "Explain what ACID stands for in databases.",
            "options": [],
            "correct_answer": "Atomicity, Consistency, Isolation, Durability",
            "explanation": "Four guarantees of relational database transactions.",
            "difficulty": "medium",
            "topic_name": "Dictionaries",
            "max_marks": 2.0,
        },
    ])
    monkeypatch.setattr(qg, "llm_available", lambda: True)
    monkeypatch.setattr(qg, "call_llm", lambda *args, **kwargs: (mock_questions, "mock-gemini"))

    gen_resp = client.post(
        "/api/v1/quizzes/generate",
        json={
            "subject_id": subj_id,
            "topic_name": "Dictionaries",
            "num_questions": 2,
            "difficulty": "medium",
            "exam_kind": "PRACTICE_QUIZ",
        },
    )
    assert gen_resp.status_code == 200
    attempt_id = gen_resp.json()["data"]["id"]

    detail_resp = client.get(f"/api/v1/quizzes/{attempt_id}")
    assert detail_resp.status_code == 200
    qs = detail_resp.json()["data"]["questions"]
    assert len(qs) == 2
    tf_q = next(q for q in qs if q["question_type"] == "TRUE_FALSE")
    short_q = next(q for q in qs if q["question_type"] == "SHORT")
    assert tf_q["options"] == ["True", "False"]

    # Force mocked LLM evaluator returning Python lists for improvement_suggestions/concepts (tests list coercion fix)
    monkeypatch.setattr(eval_svc, "llm_available", lambda: True)
    monkeypatch.setattr(
        eval_svc,
        "call_llm",
        lambda *args, **kwargs: (
            json.dumps({
                "score": 0.0,
                "is_correct": False,
                "explanation": ["Missing ACID definitions."],
                "model_answer": "Atomicity, Consistency, Isolation, Durability",
                "missing_concepts": ["Atomicity", "Isolation"],
                "improvement_suggestions": ["Define each letter clearly.", "Give a bank transfer example."],
                "confidence_score": 0.9,
            }),
            "mock-gemini",
        ),
    )

    submit_resp = client.post(
        f"/api/v1/quizzes/{attempt_id}/submit",
        json={
            "answers": {
                str(tf_q["id"]): "False",
                str(short_q["id"]): "not sure",
            }
        },
    )
    assert submit_resp.status_code == 200
    submitted = submit_resp.json()["data"]
    assert submitted["status"] == "SUBMITTED"

    # Check analytics scaling: NEVER > 100% (fixes 8000% double-multiplication bug)
    perf_resp = client.get("/api/v1/analytics/performance")
    assert perf_resp.status_code == 200
    perf = perf_resp.json()["data"]
    assert 0.0 <= perf["average_percentage"] <= 100.0
    assert 0.0 <= perf["accuracy_rate"] <= 1.0
    assert perf["quiz_count"] >= 1
    assert isinstance(perf["subject_breakdown"], list)
    assert isinstance(perf["daily_trend"], list)

    # Check Weak Topics schema alignment
    weak_resp = client.get("/api/v1/analytics/weak-topics")
    assert weak_resp.status_code == 200
    weak = weak_resp.json()["data"]
    assert len(weak) >= 1
    assert weak[0]["priority"] in {"HIGH", "MEDIUM", "LOW"}
    assert 0.0 <= weak[0]["failure_rate"] <= 1.0
    assert weak[0]["attempts_count"] >= 2

    # Check Knowledge Map schema alignment
    km_resp = client.get("/api/v1/analytics/knowledge-map")
    assert km_resp.status_code == 200
    km = km_resp.json()["data"]
    assert "mastery_percentage" in km
    assert isinstance(km["subjects"], list)
    assert len(km["nodes"]) > 0
    assert "name" in km["nodes"][0] and "mastery" in km["nodes"][0]

    # Check Readiness Report schema alignment
    rep_resp = client.get("/api/v1/reports/exam-readiness", params={"subject_id": subj_id})
    assert rep_resp.status_code == 200
    rep = rep_resp.json()["data"]
    assert bool(rep["student_name"])
    assert rep["subject_name"]
    assert 0.0 <= rep["overall_readiness_score"] <= 100.0

    # Check System Diagnostics includes live DB & Vector Store engines (admin-only)
    from database.models import User
    from backend.security import create_access_token, hash_password

    assert client.get("/api/v1/diagnostics/system").status_code == 401
    seed_db = SessionLocal()
    try:
        seed_db.add(
            User(
                username="p8_diag_admin",
                email="p8_diag_admin@example.com",
                hashed_password=hash_password("AdminPass123!"),
                full_name="Phase8 Admin",
                role="admin",
                is_active=True,
            )
        )
        seed_db.commit()
    finally:
        seed_db.close()

    admin_headers = {"Authorization": f"Bearer {create_access_token({'sub': 'p8_diag_admin'})}"}
    diag_resp = client.get("/api/v1/diagnostics/system", headers=admin_headers)
    assert diag_resp.status_code == 200
    diag = diag_resp.json()["data"]
    assert "database_engine" in diag
    assert "vector_store_engine" in diag


def test_voice_capabilities_and_transcribe_endpoint(isolated_client, monkeypatch):
    client, _ = isolated_client

    cap_resp = client.get("/api/v1/voice/capabilities")
    assert cap_resp.status_code == 200
    caps = cap_resp.json()["data"]
    assert "supported_formats" in caps
    assert "webm" in caps["supported_formats"]
    assert caps["providers"]["browser_web_speech"]["available"] is True

    # Empty audio must return 400
    empty_resp = client.post(
        "/api/v1/voice/transcribe",
        files={"audio": ("empty.webm", b"", "audio/webm")},
    )
    assert empty_resp.status_code == 400

    # Disallowed format must return 400
    bad_ext = client.post(
        "/api/v1/voice/transcribe",
        files={"audio": ("payload.exe", b"MZ1234", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Without API keys configured -> clean 503 error
    import services.voice_service as voice_svc
    monkeypatch.setattr(voice_svc.settings, "reload", lambda: None)
    monkeypatch.setattr(voice_svc, "settings", SimpleNamespace(
        GEMINI_API_KEY="",
        OPENAI_API_KEY="",
        GEMINI_AUDIO_MODEL="gemini-2.0-flash",
        reload=lambda: None,
    ))
    no_key_resp = client.post(
        "/api/v1/voice/transcribe",
        files={"audio": ("voice.webm", b"WEBM_FAKE_BYTES", "audio/webm;codecs=opus")},
    )
    assert no_key_resp.status_code == 503

    # With mocked Gemini audio transcription -> returns clean transcript
    monkeypatch.setattr(
        voice_svc,
        "_transcribe_with_gemini",
        lambda audio_bytes, mime_type, language, context_hint: {
            "transcript": "Explain how ACID transactions work in PostgreSQL.",
            "provider": "gemini",
            "model": "gemini-2.0-flash",
            "mime_type": mime_type,
            "language": language,
            "bytes_processed": len(audio_bytes),
        },
    )
    monkeypatch.setattr(voice_svc, "settings", SimpleNamespace(
        GEMINI_API_KEY="test-gemini-key",
        OPENAI_API_KEY="",
        GEMINI_AUDIO_MODEL="gemini-2.0-flash",
        reload=lambda: None,
    ))

    ok_resp = client.post(
        "/api/v1/voice/transcribe",
        files={"audio": ("voice.webm", b"WEBM_AUDIO_CONTENT_1234", "audio/webm;codecs=opus")},
        data={"language": "en", "context_hint": "DBMS"},
    )
    assert ok_resp.status_code == 200
    tr = ok_resp.json()["data"]
    assert tr["transcript"] == "Explain how ACID transactions work in PostgreSQL."
    assert tr["provider"] == "gemini"
    assert tr["mime_type"] == "audio/webm"


def test_localhost_8000_cors_and_provider_telemetry_cache(isolated_client):
    client, _ = isolated_client
    from backend.config import settings
    assert settings.is_allowed_origin("http://127.0.0.1:8000")
    assert settings.is_allowed_origin("http://localhost:8000")

    preflight = client.options(
        "/api/v1/providers/telemetry",
        headers={
            "Origin": "http://127.0.0.1:8000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "http://127.0.0.1:8000"

    r1 = client.get("/api/v1/providers/telemetry")
    assert r1.status_code == 200
    data1 = r1.json()["data"]
    assert "gemini" in data1 and "openai" in data1 and "active_provider" in data1

    # Immediate second call should return cached fast without failing
    r2 = client.get("/api/v1/providers/telemetry")
    assert r2.status_code == 200


def test_gemini_audio_fallback_chain_and_silence_normalization(monkeypatch):
    from google import genai as real_genai
    import services.voice_service as voice_svc

    monkeypatch.setattr(voice_svc, "settings", SimpleNamespace(
        GEMINI_API_KEY="test-key",
        OPENAI_API_KEY="",
        GEMINI_AUDIO_MODEL="gemini-3.5-flash",
        GEMINI_FALLBACK_MODELS=["gemini-3.5-flash-lite", "gemini-3.8-flash"],
        reload=lambda: None,
    ))

    called_models = []

    def fake_generate(model, contents):
        called_models.append(model)
        if model == "gemini-3.5-flash":
            raise RuntimeError("429 RESOURCE_EXHAUSTED quota limit")
        return SimpleNamespace(text="[NO_SPEECH]")

    monkeypatch.setattr(
        real_genai,
        "Client",
        lambda api_key: SimpleNamespace(
            models=SimpleNamespace(generate_content=fake_generate)
        ),
    )

    res = voice_svc.transcribe_audio_bytes(
        audio_bytes=b"RIFF1234WAVEfmt ",
        filename="test.wav",
        content_type="audio/wav",
    )
    assert called_models == ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
    assert res["model"] == "gemini-3.5-flash-lite"
    assert res["transcript"] == ""


def test_tutor_conversational_greeting_syllabus_and_relevance_filtering(isolated_client, monkeypatch):
    client, _ = isolated_client
    local_embedder = LocalSemanticEmbeddingGenerator()
    monkeypatch.setattr(doc_svc, "get_embedding_generator", lambda: local_embedder)
    monkeypatch.setattr(retriever_mod, "get_embedding_generator", lambda: local_embedder)

    seed_resp = client.post("/api/v1/subjects/seed-defaults")
    assert seed_resp.status_code == 200

    # Index unrelated networking note
    client.post(
        "/api/v1/documents/upload-text",
        json={
            "title": "TCP Handshake Notes",
            "content": "TCP uses a three-way handshake SYN, SYN-ACK, ACK to establish reliable connections.",
            "topic_name": "Networking",
        },
    )

    import services.tutor_service as ts
    captured_prompts = []

    def fake_llm(prompt, system, **kwargs):
        captured_prompts.append((prompt, system))
        if "STUDENT MESSAGE: Hi" in prompt:
            return ("Hi there! I see you're studying Python, DSA, and DBMS. How can I help?", "mock-gemini")
        if "syllabus" in prompt.lower():
            return ("Your syllabus includes CS302 Python Programming and CS303 Data Structures.", "mock-gemini")
        return ("Photosynthesis converts light energy into chemical energy.", "mock-gemini")

    monkeypatch.setattr(ts, "_call_llm", fake_llm)
    monkeypatch.setattr(ts, "get_ai_provider", lambda preferred=None: SimpleNamespace(is_available=lambda: True, get_model_name=lambda: "mock-gemini"))

    # 1. Conversational greeting: zero irrelevant TCP citations
    hi_resp = client.post("/api/v1/chat/ask", json={"question": "Hi"})
    assert hi_resp.status_code == 200
    hi_data = hi_resp.json()["data"]
    assert hi_data["context_chunks_used"] == 0
    assert hi_data["citations"] == []
    assert "Python" in hi_data["answer"]

    # 2. Syllabus query receives real DB syllabus context
    syl_resp = client.post("/api/v1/chat/ask", json={"question": "What topics are in my syllabus?"})
    assert syl_resp.status_code == 200
    assert any("Python Basics, Variables & Control Flow" in p for p, _ in captured_prompts)

    # 3. Off-topic general question does NOT attach TCP document citation
    gen_resp = client.post("/api/v1/chat/ask", json={"question": "Explain photosynthesis in plants"})
    assert gen_resp.status_code == 200
    assert gen_resp.json()["data"]["citations"] == []

    # 4. On-topic TCP question DOES match and attach TCP document citation
    tcp_resp = client.post("/api/v1/chat/ask", json={"question": "Explain TCP three-way handshake SYN ACK"})
    assert tcp_resp.status_code == 200
    tcp_data = tcp_resp.json()["data"]
    assert tcp_data["context_chunks_used"] >= 1
    assert "TCP_Handshake_Notes" in tcp_data["citations"][0]["document_name"]


def test_clean_tutor_answer_strips_source_tags_and_fixes_headings():
    from services.tutor_service import clean_tutor_answer_text

    dirty = (
        "**## Scheduling Overview**\n"
        "###Types of Schedules\n"
        "Scheduling decides execution order (Source 2). Serial and non-serial (Source 5) "
        "or recoverable schedules (Source 1, Source 3) and strict [Source 4] prevent conflicts.\n"
        "```python\n"
        "# keep code comment intact\n"
        "x = '(Source 1)'\n"
        "```"
    )
    cleaned = clean_tutor_answer_text(dirty)
    prose = cleaned.split("```")[0]
    assert "(Source " not in prose
    assert "[Source " not in prose
    assert "## Scheduling Overview" in cleaned
    assert "### Types of Schedules" in cleaned
    assert "**##" not in cleaned
    assert "execution order." in cleaned
    assert "# keep code comment intact" in cleaned
    assert "x = '(Source 1)'" in cleaned


def test_multi_student_registration_isolation_and_db_persistence(isolated_client, monkeypatch):
    client, _ = isolated_client
    local_embedder = LocalSemanticEmbeddingGenerator()
    monkeypatch.setattr(doc_svc, "get_embedding_generator", lambda: local_embedder)
    monkeypatch.setattr(retriever_mod, "get_embedding_generator", lambda: local_embedder)

    # Register & login Student A
    reg_a = client.post(
        "/api/v1/auth/register",
        json={
            "username": "alice_cs",
            "password": "Password123!",
            "full_name": "Alice Johnson",
            "email": "alice@example.edu",
        },
    )
    assert reg_a.status_code == 200
    login_a = client.post("/api/v1/auth/login", json={"username": "alice_cs", "password": "Password123!"})
    assert login_a.status_code == 200
    token_a = login_a.json()["data"]["access_token"]
    assert login_a.json()["data"]["user"]["username"] == "alice_cs"
    hdr_a = {"Authorization": f"Bearer {token_a}"}

    # Student A creates subject, uploads note, updates profile
    subj_a = client.post(
        "/api/v1/subjects",
        headers=hdr_a,
        json={"name": "Machine Learning", "code": "ML401", "semester": "7th Semester"},
    )
    assert subj_a.status_code == 200
    subj_a_id = subj_a.json()["data"]["id"]

    doc_a = client.post(
        "/api/v1/documents/upload-text",
        headers=hdr_a,
        json={
            "title": "Alice Gradient Notes",
            "content": "Gradient descent iteratively minimizes differentiable loss functions by following the negative gradient.",
            "subject_id": subj_a_id,
        },
    )
    assert doc_a.status_code == 200

    # Register & login Student B
    reg_b = client.post(
        "/api/v1/auth/register",
        json={
            "username": "bob_ece",
            "password": "Password456!",
            "full_name": "Bob Carter",
            "email": "bob@example.edu",
        },
    )
    assert reg_b.status_code == 200
    login_b = client.post("/api/v1/auth/login", json={"username": "bob_ece", "password": "Password456!"})
    assert login_b.status_code == 200
    token_b = login_b.json()["data"]["access_token"]
    hdr_b = {"Authorization": f"Bearer {token_b}"}

    # Student B must see an isolated workspace (own profile, zero Alice subjects/docs/chats)
    prof_b = client.get("/api/v1/students/profile", headers=hdr_b).json()["data"]
    assert prof_b["name"] == "Bob Carter"

    subs_b = client.get("/api/v1/subjects", headers=hdr_b).json()["data"]
    assert subs_b == []

    docs_b = client.get("/api/v1/documents", headers=hdr_b).json()["data"]
    assert docs_b == []

    convs_b = client.get("/api/v1/chat/conversations", headers=hdr_b).json()["data"]
    assert convs_b == []

    # Student A still has full persisted workspace in DB
    prof_a = client.get("/api/v1/students/profile", headers=hdr_a).json()["data"]
    assert prof_a["name"] == "Alice Johnson"
    subs_a = client.get("/api/v1/subjects", headers=hdr_a).json()["data"]
    assert len(subs_a) == 1 and subs_a[0]["code"] == "ML401"
    docs_a = client.get("/api/v1/documents", headers=hdr_a).json()["data"]
    assert len(docs_a) == 1 and "Alice_Gradient_Notes" in docs_a[0]["filename"]


def test_openai_auth_error_trips_circuit_and_configure_clear(isolated_client, monkeypatch):
    client, SessionLocal = isolated_client
    from database.models import User
    from backend.security import create_access_token, hash_password
    from models.ai_provider import AIProviderManager, OpenAIProvider
    import backend.routers.providers as prov_router

    mgr = AIProviderManager()
    mgr.openai_circuit.reset()

    monkeypatch.setattr(OpenAIProvider, "is_available", lambda self: True)
    monkeypatch.setattr(
        OpenAIProvider,
        "generate_text",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("401 expired_secret_key")),
    )
    # Force Gemini unavailable so OpenAI fallback runs and trips open immediately on 401
    from models.ai_provider import GeminiProvider
    monkeypatch.setattr(GeminiProvider, "is_available", lambda self: False)

    text, prov, _, is_fb = mgr.generate_text_with_resilience("Hello")
    assert prov == "Offline" and is_fb is True
    assert mgr.openai_circuit.state == "OPEN"
    mgr.openai_circuit.reset()

    # Configure endpoint must require admin auth and accept clearing/updating keys without touching disk .env
    captured = {}
    monkeypatch.setattr(prov_router, "update_env_file", lambda d: captured.update(d))
    assert client.post("/api/v1/providers/configure", json={"openai_api_key": ""}).status_code == 401

    seed_db = SessionLocal()
    try:
        seed_db.add(
            User(
                username="p8_cfg_admin",
                email="p8_cfg_admin@example.com",
                hashed_password=hash_password("AdminPass123!"),
                full_name="Config Admin",
                role="admin",
                is_active=True,
            )
        )
        seed_db.commit()
    finally:
        seed_db.close()

    admin_headers = {"Authorization": f"Bearer {create_access_token({'sub': 'p8_cfg_admin'})}"}
    cfg_resp = client.post(
        "/api/v1/providers/configure",
        json={"openai_api_key": ""},
        headers=admin_headers,
    )
    assert cfg_resp.status_code == 200
    assert captured.get("OPENAI_API_KEY") == ""


def test_retrieve_chunks_skips_embedding_when_store_empty(isolated_client, monkeypatch):
    import rag.retriever as retriever_mod

    class _FailIfCalledEmbedder:
        def embed_text(self, text: str):
            raise AssertionError("embed_text must not be called when vector store has no candidate chunks")

    monkeypatch.setattr(retriever_mod, "get_embedding_generator", lambda: _FailIfCalledEmbedder())
    res = retriever_mod.retrieve_chunks("Explain relational normalization")
    assert res.chunks == []
    assert res.query_embedding == []


def test_gemini_embedding_query_cache_hits_once(monkeypatch):
    from types import SimpleNamespace
    from rag.embeddings import GeminiEmbeddingGenerator

    GeminiEmbeddingGenerator.clear_cache()
    gen = GeminiEmbeddingGenerator(api_key="AIzaTestCacheKey_0001")
    call_count = 0

    class _FakeModels:
        def embed_content(self, model, contents):
            nonlocal call_count
            call_count += 1
            return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.25, 0.75])])

    monkeypatch.setattr(gen, "_get_client", lambda: SimpleNamespace(models=_FakeModels()))

    v1 = gen.embed_text("What is normalization?")
    v2 = gen.embed_text("What is normalization?")
    assert v1 == [0.25, 0.75]
    assert v2 == [0.25, 0.75]
    assert call_count == 1


def test_provider_telemetry_parallel_and_ttl_cached(monkeypatch):
    import threading
    from models.ai_provider import AIProviderManager, GeminiProvider, OpenAIProvider

    monkeypatch.setenv("GEMINI_API_KEY", "test_gemini_parallel_key")
    monkeypatch.setenv("OPENAI_API_KEY", "test_openai_parallel_key")
    mgr = AIProviderManager()
    mgr.invalidate_telemetry_cache()
    assert mgr._telemetry_ttl_seconds == 120.0

    barrier = threading.Barrier(2, timeout=2.0)
    calls = {"gemini": 0, "openai": 0}

    def fake_gemini_test(self):
        calls["gemini"] += 1
        barrier.wait()
        return True, "SUCCESS"

    def fake_openai_test(self):
        calls["openai"] += 1
        barrier.wait()
        return True, "SUCCESS"

    monkeypatch.setattr(GeminiProvider, "is_available", lambda self: True)
    monkeypatch.setattr(OpenAIProvider, "is_available", lambda self: True)
    monkeypatch.setattr(GeminiProvider, "test_connection", fake_gemini_test)
    monkeypatch.setattr(OpenAIProvider, "test_connection", fake_openai_test)

    first = mgr.get_telemetry()
    assert first["gemini"]["connection"] == "SUCCESS"
    assert first["openai"]["connection"] == "SUCCESS"
    assert calls == {"gemini": 1, "openai": 1}

    # Immediate repeat call must hit 120s cache without triggering remote checks again
    second = mgr.get_telemetry()
    assert second["active_provider"] == first["active_provider"]
    assert calls == {"gemini": 1, "openai": 1}


def test_health_endpoints_support_head_for_uptime_monitors(isolated_client):
    client, _ = isolated_client
    for path in ("/api/v1/diagnostics/health", "/api/health"):
        get_resp = client.get(path)
        assert get_resp.status_code == 200
        head_resp = client.head(path)
        assert head_resp.status_code == 200


