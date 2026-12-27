"""Phase 14: AI Tutor Real-Time Web Research, Gemini Search Grounding & Clickable Citations Tests."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import backend.main as main_mod
from backend.deps import get_db_session
from database.crud import ensure_default_user
from database.database import Base
from models.ai_provider import AIProviderManager, GeminiProvider, OfflineMockProvider
from services.tutor_service import (
    clean_tutor_answer_text,
    get_tutor_response,
    should_use_web_research,
)
from tools.web_research import WebResearchTool, is_safe_public_url


@pytest.fixture
def tutor_web_client(tmp_path, monkeypatch):
    """Isolated SQLite DB + TestClient for AI Tutor web research endpoint tests."""
    db_file = tmp_path / "phase14_web_research.db"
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
        ensure_default_user(db)
        db.commit()

    def _override_db():
        db = SessionLocal()
        try:
            yield db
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


def test_url_safety_blocks_private_and_local_targets():
    assert is_safe_public_url("https://docs.python.org/3/whatsnew/3.13.html") is True
    assert is_safe_public_url("http://en.wikipedia.org/wiki/Transformer") is True
    assert is_safe_public_url("http://127.0.0.1:8000/secret") is False
    assert is_safe_public_url("http://localhost:5173/") is False
    assert is_safe_public_url("http://169.254.169.254/latest/meta-data/") is False
    assert is_safe_public_url("http://192.168.1.10/admin") is False
    assert is_safe_public_url("javascript:alert(1)") is False
    assert is_safe_public_url("ftp://example.com/file") is False


def test_automatic_web_research_trigger_logic():
    # Greetings & casual messages must not trigger web search
    assert should_use_web_research("Hi") is False
    assert should_use_web_research("Hello tutor!") is False
    assert should_use_web_research("Thanks") is False

    # Personal workspace / attached file questions stay local unless explicit web cue is present
    assert should_use_web_research("What are my syllabus subjects?", relevant_chunks=[]) is False
    assert should_use_web_research("Summarize this attached document", has_attachments=True) is False

    # Current events, latest versions, comparisons, and ungrounded external questions trigger automatically
    assert should_use_web_research("What are the latest features of Python 3.13?", relevant_chunks=[]) is True
    assert should_use_web_research("Search online for React 19 server actions", relevant_chunks=[{"score": 0.9}]) is True
    assert should_use_web_research("Explain quantum key distribution", relevant_chunks=[]) is True

    # Strongly matched uploaded course material without recency/web cues does not need web search
    assert should_use_web_research("Explain BCNF from notes", relevant_chunks=[{"score": 0.85}]) is False


def test_gemini_google_search_grounding_extraction_and_400_fallback(monkeypatch):
    provider = GeminiProvider(api_key="test_key_AIzaNotReal", model="gemini-3.5-flash")

    fake_response = SimpleNamespace(
        text="Python 3.13 introduced an experimental JIT compiler and free-threaded build mode.",
        candidates=[
            SimpleNamespace(
                grounding_metadata=SimpleNamespace(
                    web_search_queries=["Python 3.13 release features"],
                    grounding_chunks=[
                        SimpleNamespace(
                            web=SimpleNamespace(
                                uri="https://docs.python.org/3/whatsnew/3.13.html",
                                title="What's New In Python 3.13 - Python Docs",
                            )
                        ),
                        SimpleNamespace(
                            web=SimpleNamespace(
                                uri="https://blog.python.org/2024/10/python-3130-final-released/",
                                title="Python 3.13.0 Released",
                            )
                        ),
                    ],
                    grounding_supports=[
                        SimpleNamespace(
                            segment=SimpleNamespace(text="Experimental free-threaded CPython build (PEP 703)."),
                            grounding_chunk_indices=[0],
                        )
                    ],
                )
            )
        ],
    )

    with patch("google.genai.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_client.models.generate_content.return_value = fake_response

        out_sources = []
        txt = provider.generate_text(
            "What is new in Python 3.13?",
            enable_web_search=True,
            grounding_sources_out=out_sources,
        )
        assert "Python 3.13" in txt
        assert len(out_sources) == 2
        assert out_sources[0]["source_type"] == "web"
        assert out_sources[0]["url"] == "https://docs.python.org/3/whatsnew/3.13.html"
        assert "PEP 703" in out_sources[0]["excerpt"]

        # Verify GoogleSearch tool was attached to GenerateContentConfig
        call_cfg = mock_client.models.generate_content.call_args.kwargs["config"]
        assert getattr(call_cfg, "tools", None) is not None

    # Verify graceful recovery when a model rejects google_search tool with 400 INVALID_ARGUMENT
    with patch("google.genai.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_client.models.generate_content.side_effect = [
            Exception("400 INVALID_ARGUMENT: google_search not supported on this model"),
            SimpleNamespace(text="Fallback without search tool succeeded.", candidates=[]),
        ]
        txt2 = provider.generate_text("Explain TCP", enable_web_search=True)
        assert "Fallback without search tool succeeded." in txt2


def test_clean_tutor_preserves_markdown_links_and_strips_source_tags():
    raw = "###Normalization\nPython 3.13 adds [PEP 703](https://docs.python.org/3/whatsnew/3.13.html) (Source 1)."
    cleaned = clean_tutor_answer_text(raw)
    assert "### Normalization" in cleaned
    assert "[PEP 703](https://docs.python.org/3/whatsnew/3.13.html)" in cleaned
    assert "(Source 1)" not in cleaned


def test_offline_mock_synthesizes_live_web_blocks():
    offline = OfflineMockProvider()
    prompt = (
        "WEB RESEARCH SOURCES (retrieved live across multiple websites):\n"
        "[Web Result 1] Python Docs\n"
        "URL: https://docs.python.org/3/whatsnew/3.13.html\n"
        "Domain: docs.python.org\n"
        "Retrieved Content:\nPython 3.13 introduces experimental JIT and free-threading.\n\n"
        "---\n\nSTUDENT QUESTION: Latest Python features?"
    )
    out = offline.generate_text(prompt)
    assert "[Python Docs](https://docs.python.org/3/whatsnew/3.13.html)" in out
    assert "docs.python.org" in out


def test_chat_ask_and_stream_preserve_flow_and_persist_web_citations(tutor_web_client, monkeypatch):
    mock_web_payload = {
        "ok": True,
        "query": "What are the latest features of Python 3.13?",
        "sources": [
            {
                "source_type": "web",
                "title": "What's New In Python 3.13",
                "document_name": "What's New In Python 3.13",
                "filename": "docs.python.org",
                "url": "https://docs.python.org/3/whatsnew/3.13.html",
                "domain": "docs.python.org",
                "page_number": 1,
                "excerpt": "Experimental JIT and free-threaded mode.",
                "content": "Python 3.13 introduces an improved interactive interpreter, free-threaded mode (PEP 703), and an experimental JIT.",
                "chunk_index": 0,
            },
            {
                "source_type": "web",
                "title": "Python 3.13.0 Final Released",
                "document_name": "Python 3.13.0 Final Released",
                "filename": "blog.python.org",
                "url": "https://blog.python.org/2024/10/python-3130-final-released/",
                "domain": "blog.python.org",
                "page_number": 1,
                "excerpt": "Released October 7, 2024.",
                "content": "Python 3.13.0 is the newest major release of the Python programming language.",
                "chunk_index": 1,
            },
        ],
        "context_block": (
            "[Web Result 1] What's New In Python 3.13\n"
            "URL: https://docs.python.org/3/whatsnew/3.13.html\nDomain: docs.python.org\n"
            "Retrieved Content:\nExperimental JIT and free-threaded mode (PEP 703)."
        ),
        "facts_count": 2,
        "grounded": True,
    }

    monkeypatch.setattr("services.tutor_service.perform_live_web_research", lambda *a, **k: mock_web_payload)
    monkeypatch.setattr("backend.routers.chat.perform_live_web_research", lambda *a, **k: mock_web_payload)

    def _fake_stream(self, prompt, system_instruction="", temperature=0.3, max_tokens=2000, preferred=None, **kwargs):
        assert kwargs.get("enable_web_search") is True
        assert "WEB RESEARCH SOURCES" in prompt
        yield {"type": "provider_info", "provider": "Gemini", "model": "gemini-3.5-flash"}
        yield {
            "type": "token",
            "text": "Python 3.13 introduces free-threaded mode ([Python Docs](https://docs.python.org/3/whatsnew/3.13.html)).",
        }
        yield {
            "type": "web_sources",
            "sources": [
                {
                    "source_type": "web",
                    "title": "PEP 703 Official Specification",
                    "document_name": "PEP 703 Official Specification",
                    "filename": "peps.python.org",
                    "url": "https://peps.python.org/pep-0703/",
                    "domain": "peps.python.org",
                    "page_number": 1,
                    "excerpt": "Making the Global Interpreter Lock Optional in CPython.",
                    "chunk_index": 0,
                }
            ],
        }
        yield {"type": "done", "provider": "Gemini", "model": "gemini-3.5-flash"}

    monkeypatch.setattr(AIProviderManager, "stream_text_with_resilience", _fake_stream)
    monkeypatch.setattr(
        AIProviderManager,
        "generate_text_with_resilience",
        lambda self, prompt, system_instruction="", **kw: (
            "Synthesized overview citing [Python Docs](https://docs.python.org/3/whatsnew/3.13.html).",
            "Gemini",
            "gemini-3.5-flash",
            False,
        ),
    )

    # 1. Verify SSE stream emits searching_web, source events, tokens, done, and persists clickable citations
    stream_resp = tutor_web_client.post(
        "/api/v1/chat/stream",
        json={"question": "What are the latest features of Python 3.13?", "style": "Detailed explanation"},
    )
    assert stream_resp.status_code == 200
    body = stream_resp.text
    assert '"stage": "searching_web"' in body
    assert "https://docs.python.org/3/whatsnew/3.13.html" in body
    assert "https://peps.python.org/pep-0703/" in body
    assert "event: done" in body

    # Extract conversation_id from done event and verify DB message persistence
    conv_id = None
    for line in body.splitlines():
        if line.strip().startswith("data:") and "conversation_id" in line and "message_id" in line:
            conv_id = json.loads(line.split("data:", 1)[1].strip())["conversation_id"]
            break
    assert conv_id is not None

    hist_resp = tutor_web_client.get(f"/api/v1/chat/conversations/{conv_id}/messages")
    assert hist_resp.status_code == 200
    assistant_msg = [m for m in hist_resp.json()["data"] if m["role"] == "assistant"][-1]
    saved_citations = json.loads(assistant_msg["citations_json"])
    saved_urls = {c.get("url") for c in saved_citations}
    assert "https://docs.python.org/3/whatsnew/3.13.html" in saved_urls
    assert "https://blog.python.org/2024/10/python-3130-final-released/" in saved_urls
    assert "https://peps.python.org/pep-0703/" in saved_urls

    # 2. Verify sync /chat/ask endpoint returns CitationItem list with clickable URLs
    ask_resp = tutor_web_client.post(
        "/api/v1/chat/ask",
        json={"question": "What are the latest features of Python 3.13?", "conversation_id": conv_id},
    )
    assert ask_resp.status_code == 200
    ask_data = ask_resp.json()["data"]
    assert any(c.get("url") == "https://docs.python.org/3/whatsnew/3.13.html" for c in ask_data["citations"])
    assert any(c.get("domain") == "blog.python.org" for c in ask_data["citations"])

    # 3. Verify direct tutor_service and WebResearchTool preserve contract
    with patch("tools.web_research.perform_live_web_research", return_value=mock_web_payload):
        tool_out = WebResearchTool().execute(query="Python 3.13 features", max_results=2)
        assert tool_out["ok"] is True
        assert tool_out["facts_count"] == 2
        assert tool_out["retrieved_facts"][0]["source"].startswith("https://")
