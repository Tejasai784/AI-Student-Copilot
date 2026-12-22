"""Phase 9 Tests: AI Academic Tutor Image & Document Attachments."""
from __future__ import annotations

import base64
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.config import settings
from backend.deps import get_db_session
from backend.main import app
from database.crud import ensure_default_user
from database.database import Base
from models.ai_provider import GeminiProvider, OfflineMockProvider, OpenAIProvider

# Valid 1x1 transparent PNG
VALID_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


@pytest.fixture
def isolated_chat_client(tmp_path, monkeypatch):
    """Provides an isolated in-memory SQLite DB and temp attachment directory."""
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)

    seed = SessionLocal()
    ensure_default_user(seed)
    seed.commit()
    seed.close()

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db_session] = _override_db
    client = TestClient(app)
    try:
        yield client, SessionLocal
    finally:
        app.dependency_overrides.pop(get_db_session, None)
        Base.metadata.drop_all(bind=engine)


def _register_and_login(client: TestClient, username: str, password: str = "StrongPass123!"):
    r = client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": password, "full_name": username.title()},
    )
    assert r.status_code == 200
    tok = client.post("/api/v1/auth/login", json={"username": username, "password": password}).json()["data"]["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_image_attachment_upload_validation_isolation_and_delete(isolated_chat_client):
    client, _ = isolated_chat_client
    hdr_a = _register_and_login(client, "alice_att")
    hdr_b = _register_and_login(client, "bob_att")

    # 1. Valid PNG upload
    up = client.post(
        "/api/v1/chat/attachments",
        headers=hdr_a,
        files={"file": ("circuit_diagram.png", VALID_PNG_BYTES, "image/png")},
    )
    assert up.status_code == 200
    att = up.json()["data"]
    assert att["kind"] == "image"
    assert att["content_type"] == "image/png"
    assert att["filename"] == "circuit_diagram.png"
    att_id = att["id"]

    # 2. Owner can fetch image bytes with nosniff header
    content_resp = client.get(f"/api/v1/chat/attachments/{att_id}/content", headers=hdr_a)
    assert content_resp.status_code == 200
    assert content_resp.content == VALID_PNG_BYTES
    assert content_resp.headers.get("x-content-type-options") == "nosniff"

    # 3. Other student cannot read or delete Alice's attachment
    assert client.get(f"/api/v1/chat/attachments/{att_id}/content", headers=hdr_b).status_code == 403
    assert client.delete(f"/api/v1/chat/attachments/{att_id}", headers=hdr_b).status_code == 403

    # 4. Reject fake PNG, forbidden SVG/HTML, and empty file
    assert client.post(
        "/api/v1/chat/attachments",
        headers=hdr_a,
        files={"file": ("fake.png", b"not actually a png", "image/png")},
    ).status_code == 400
    assert client.post(
        "/api/v1/chat/attachments",
        headers=hdr_a,
        files={"file": ("xss.svg", b"<svg></svg>", "image/svg+xml")},
    ).status_code == 400
    assert client.post(
        "/api/v1/chat/attachments",
        headers=hdr_a,
        files={"file": ("empty.txt", b"", "text/plain")},
    ).status_code == 400
    assert client.post(
        "/api/v1/chat/attachments",
        headers=hdr_a,
        files={"file": ("../evil.txt", b"hello", "text/plain")},
    ).status_code == 400

    # 5. Owner can delete staged attachment cleanly
    del_resp = client.delete(f"/api/v1/chat/attachments/{att_id}", headers=hdr_a)
    assert del_resp.status_code == 200
    assert client.get(f"/api/v1/chat/attachments/{att_id}/content", headers=hdr_a).status_code == 404


def test_document_attachment_extraction_ask_and_history_persistence(isolated_chat_client, monkeypatch):
    client, _ = isolated_chat_client
    import services.tutor_service as tutor_mod

    note_text = (
        "Third Normal Form (3NF) eliminates transitive functional dependencies so every non-prime "
        "attribute depends directly on the primary key."
    )
    up = client.post(
        "/api/v1/chat/attachments",
        files={"file": ("dbms_3nf_notes.txt", note_text.encode("utf-8"), "text/plain")},
    )
    assert up.status_code == 200
    att = up.json()["data"]
    assert att["kind"] == "document"
    assert att["total_pages"] >= 1
    assert att["char_count"] >= len(note_text) - 5

    captured = {}

    class _FakeGemini:
        def is_available(self):
            return True

        def get_model_name(self):
            return "Gemini (mock)"

        def generate_text(self, prompt, system_instruction="", **kwargs):
            captured["prompt"] = prompt
            return "3NF removes transitive dependencies so non-prime attributes depend directly on the primary key."

    monkeypatch.setattr(tutor_mod, "get_ai_provider", lambda preferred=None: _FakeGemini())
    monkeypatch.setattr(
        tutor_mod.AIProviderManager,
        "generate_text_with_resilience",
        lambda self, prompt, system_instruction="", **kwargs: (
            _FakeGemini().generate_text(prompt, system_instruction, **kwargs),
            "Gemini",
            "mock",
            False,
        ),
    )

    # Send attachment-only message (empty question)
    ask = client.post(
        "/api/v1/chat/ask",
        json={"question": "", "attachment_ids": [att["id"]], "style": "Simple explanation"},
    )
    assert ask.status_code == 200
    data = ask.json()["data"]
    assert "3NF removes transitive dependencies" in data["answer"]
    assert "transitive functional dependencies" in captured["prompt"]
    assert any(c["document_name"] == "dbms_3nf_notes.txt" for c in data["citations"])
    assert len(data["attachments"]) == 1
    conv_id = data["conversation_id"]

    # History endpoint must preserve attachment metadata
    hist = client.get(f"/api/v1/chat/conversations/{conv_id}/messages")
    assert hist.status_code == 200
    msgs = hist.json()["data"]
    assert msgs[0]["role"] == "user"
    assert msgs[0]["attachments"][0]["id"] == att["id"]
    assert msgs[0]["attachments"][0]["filename"] == "dbms_3nf_notes.txt"


def test_stream_endpoint_passes_image_media_parts_and_validates_empty(isolated_chat_client, monkeypatch):
    client, _ = isolated_chat_client
    from models.ai_provider import AIProviderManager

    # Empty message with no attachments must fail 400
    assert client.post("/api/v1/chat/ask", json={"question": "   ", "attachment_ids": []}).status_code == 400
    assert client.post("/api/v1/chat/stream", json={"question": "   ", "attachment_ids": []}).status_code == 400

    up = client.post(
        "/api/v1/chat/attachments",
        files={"file": ("problem_photo.png", VALID_PNG_BYTES, "image/png")},
    )
    assert up.status_code == 200
    att = up.json()["data"]

    seen = {}

    def fake_stream(self, prompt, system_instruction="", temperature=0.3, max_tokens=2000, media_parts=None, **kwargs):
        seen["prompt"] = prompt
        seen["media_parts"] = media_parts
        yield {"type": "provider_info", "provider": "Gemini", "model": "gemini-3.5-flash-lite"}
        yield {"type": "token", "text": "The attached image shows a valid diagram."}
        yield {"type": "done", "provider": "Gemini", "model": "gemini-3.5-flash-lite"}

    monkeypatch.setattr(AIProviderManager, "stream_text_with_resilience", fake_stream)

    resp = client.post(
        "/api/v1/chat/stream",
        json={"question": "Explain this image", "attachment_ids": [att["id"]]},
    )
    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers.get("content-type", "")
    assert "The attached image shows a valid diagram." in resp.text
    assert seen["media_parts"] is not None
    assert seen["media_parts"][0]["mime_type"] == "image/png"
    assert seen["media_parts"][0]["data"] == VALID_PNG_BYTES


def test_multimodal_provider_payload_builders():
    # 1. GeminiProvider passes multimodal Part objects
    gemini = GeminiProvider(api_key="AIzaMockVisionKey_123")
    with patch("google.genai.Client") as mock_cls:
        mock_client = MagicMock()
        mock_cls.return_value = mock_client
        mock_client.models.generate_content.return_value = SimpleNamespace(text="Vision OK")
        out = gemini.generate_text(
            "What is in this diagram?",
            media_parts=[{"mime_type": "image/png", "data": VALID_PNG_BYTES, "filename": "d.png"}],
        )
        assert out == "Vision OK"
        call_kwargs = mock_client.models.generate_content.call_args.kwargs
        assert isinstance(call_kwargs["contents"], list)
        assert len(call_kwargs["contents"]) == 2
        assert call_kwargs["contents"][0] == "What is in this diagram?"

    # 2. OpenAIProvider builds image_url base64 data URI
    parts = OpenAIProvider._build_user_content(
        "Read formula",
        media_parts=[{"mime_type": "image/png", "data": VALID_PNG_BYTES, "filename": "f.png"}],
    )
    assert isinstance(parts, list)
    assert parts[0]["type"] == "text"
    assert parts[1]["type"] == "image_url"
    assert parts[1]["image_url"]["url"].startswith("data:image/png;base64,")

    # 3. OfflineMockProvider honestly reports offline mode for visual attachments
    offline_txt = OfflineMockProvider().generate_text(
        "Solve this",
        media_parts=[{"mime_type": "image/png", "data": VALID_PNG_BYTES, "filename": "quiz.png"}],
    )
    assert "quiz.png" in offline_txt
    assert "Offline Mode" in offline_txt
