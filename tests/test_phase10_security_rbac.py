"""Phase 10: Security & RBAC tests for admin-protected endpoints and minimal public health checks."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import backend.main as main_mod
import backend.routers.providers as prov_router
from backend.deps import get_db_session
from backend.security import create_access_token, create_refresh_token, hash_password
from database.crud import ensure_default_user
from database.database import Base
from database.models import User


ADMIN_ENDPOINTS = [
    ("POST", "/api/v1/providers/configure", {"openai_api_key": ""}),
    ("POST", "/api/v1/providers/test", None),
    ("GET", "/api/v1/providers/diagnostics", None),
    ("GET", "/api/v1/diagnostics/system", None),
    ("GET", "/api/diagnostics", None),
    ("GET", "/api/v1/auth/users", None),
]


@pytest.fixture
def rbac_client(tmp_path, monkeypatch):
    """Isolated SQLite DB + TestClient with student, admin, and inactive admin users."""
    db_file = tmp_path / "phase10_rbac.db"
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
                    username="student_rbac",
                    email="student_rbac@example.com",
                    hashed_password=hash_password("StudentPass123!"),
                    full_name="Regular Student",
                    role="student",
                    is_active=True,
                ),
                User(
                    username="admin_rbac",
                    email="admin_rbac@example.com",
                    hashed_password=hash_password("AdminPass123!"),
                    full_name="Portal Admin",
                    role="admin",
                    is_active=True,
                ),
                User(
                    username="inactive_admin_rbac",
                    email="inactive_admin_rbac@example.com",
                    hashed_password=hash_password("AdminPass123!"),
                    full_name="Disabled Admin",
                    role="admin",
                    is_active=False,
                ),
            ]
        )
        db.commit()
    finally:
        db.close()

    # Keep tests deterministic and avoid disk .env mutation or external HTTP calls
    captured_env: dict[str, str] = {}
    monkeypatch.setattr(prov_router, "update_env_file", lambda d: captured_env.update(d))

    from models.ai_provider import AIProviderManager, GeminiProvider, OpenAIProvider

    fake_telemetry = {
        "gemini": {
            "configured": False,
            "connection": "NOT CONFIGURED",
            "detail": "Mocked in RBAC test",
            "active_model": "gemini-3.5-flash-lite",
            "latency_ms": None,
            "circuit_state": "CLOSED",
        },
        "openai": {
            "configured": False,
            "connection": "NOT CONFIGURED",
            "detail": "Not configured",
            "active_model": "gpt-4o-mini",
            "latency_ms": None,
            "circuit_state": "CLOSED",
        },
    }
    monkeypatch.setattr(AIProviderManager, "get_telemetry", lambda self, force_refresh=False: fake_telemetry)
    monkeypatch.setattr(GeminiProvider, "test_connection", lambda self: (True, "Mocked OK"))
    monkeypatch.setattr(OpenAIProvider, "test_connection", lambda self: (False, "Mocked unconfigured"))

    main_mod.app.dependency_overrides[get_db_session] = _override_db
    main_mod.app.dependency_overrides[main_mod.get_db_session] = _override_db
    try:
        with TestClient(main_mod.app) as client:
            yield client, captured_env
    finally:
        main_mod.app.dependency_overrides.clear()
        engine.dispose()


def _request(client: TestClient, method: str, path: str, payload, headers=None):
    if method == "POST":
        return client.post(path, json=payload, headers=headers or {})
    return client.get(path, headers=headers or {})


@pytest.mark.parametrize("method,path,payload", ADMIN_ENDPOINTS)
def test_admin_endpoints_reject_anonymous_and_invalid_tokens(rbac_client, method, path, payload):
    client, _ = rbac_client

    # Anonymous request (no Authorization header or cookie) must return 401
    assert _request(client, method, path, payload).status_code == 401

    # Malformed JWT must return 401
    bad_headers = {"Authorization": "Bearer not-a-real-jwt"}
    assert _request(client, method, path, payload, bad_headers).status_code == 401

    # Refresh token must not grant access to admin endpoints
    refresh_headers = {"Authorization": f"Bearer {create_refresh_token({'sub': 'admin_rbac'})}"}
    assert _request(client, method, path, payload, refresh_headers).status_code == 401


@pytest.mark.parametrize("method,path,payload", ADMIN_ENDPOINTS)
def test_admin_endpoints_reject_student_and_inactive_admin(rbac_client, method, path, payload):
    client, _ = rbac_client

    student_headers = {"Authorization": f"Bearer {create_access_token({'sub': 'student_rbac'})}"}
    assert _request(client, method, path, payload, student_headers).status_code == 403

    inactive_headers = {"Authorization": f"Bearer {create_access_token({'sub': 'inactive_admin_rbac'})}"}
    assert _request(client, method, path, payload, inactive_headers).status_code == 403


@pytest.mark.parametrize("method,path,payload", ADMIN_ENDPOINTS)
def test_admin_endpoints_allow_active_admin_without_leaking_secrets(rbac_client, method, path, payload):
    client, captured_env = rbac_client
    admin_headers = {"Authorization": f"Bearer {create_access_token({'sub': 'admin_rbac'})}"}

    resp = _request(client, method, path, payload, admin_headers)
    assert resp.status_code == 200
    body_text = resp.text
    assert "AIza" not in body_text
    assert "sk-" not in body_text
    assert '"database_url":' not in body_text
    assert '"vector_store_path":' not in body_text

    if path == "/api/v1/providers/configure":
        assert captured_env.get("OPENAI_API_KEY") == ""


def test_public_health_endpoints_are_minimal_and_support_head(rbac_client):
    client, _ = rbac_client

    for path, expected_keys in [
        ("/api/v1/diagnostics/health", {"status", "app_name", "version", "database_connected", "timestamp"}),
        ("/api/health", {"status", "app_name", "version", "database", "timestamp"}),
    ]:
        get_resp = client.get(path)
        assert get_resp.status_code == 200
        payload = get_resp.json()
        data = payload["data"] if path.startswith("/api/v1/") else payload
        assert set(data.keys()) == expected_keys
        assert data["status"] == "healthy"
        for forbidden in ("vector_store_indexed_chunks", "database_url", "vector_store_path", "AIza", "sk-", "registered_tools", "ai_providers"):
            assert forbidden not in get_resp.text

        head_resp = client.head(path)
        assert head_resp.status_code == 200


def test_provider_telemetry_remains_accessible_without_leaking_secrets(rbac_client):
    client, _ = rbac_client
    resp = client.get("/api/v1/providers/telemetry")
    assert resp.status_code == 200
    assert "AIza" not in resp.text
    assert "sk-" not in resp.text


def test_register_cannot_self_assign_admin_role(rbac_client):
    client, _ = rbac_client
    reg_resp = client.post(
        "/api/v1/auth/register",
        json={
            "username": "sneaky_student",
            "email": "sneaky@example.com",
            "password": "StrongPassword123!",
            "full_name": "Sneaky User",
            "role": "admin",
        },
    )
    assert reg_resp.status_code == 200
    assert reg_resp.json()["data"]["role"] == "student"

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username": "sneaky_student", "password": "StrongPassword123!"},
    )
    token = login_resp.json()["data"]["access_token"]
    resp = client.get("/api/v1/diagnostics/system", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


def test_case_insensitive_username_and_email_login(rbac_client):
    client, _ = rbac_client

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "username": "CaseUser_10",
            "email": "CaseUser@Example.COM",
            "password": "StrongPassword123!",
            "full_name": "Case Test",
        },
    )
    assert reg.status_code == 200
    assert reg.json()["data"]["username"] == "CaseUser_10"
    assert reg.json()["data"]["email"] == "caseuser@example.com"

    # Case-insensitive duplicate username & email must be rejected
    dup_user = client.post(
        "/api/v1/auth/register",
        json={
            "username": "caseuser_10",
            "email": "other@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert dup_user.status_code == 400

    dup_email = client.post(
        "/api/v1/auth/register",
        json={
            "username": "different_user",
            "email": "CASEUSER@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert dup_email.status_code == 400

    # Login must work with exact case, lowercase, uppercase, padded spaces, and email
    for identifier in [
        "CaseUser_10",
        "caseuser_10",
        "CASEUSER_10",
        "  caseuser_10  ",
        "caseuser@example.com",
        "CASEUSER@EXAMPLE.COM",
    ]:
        login = client.post(
            "/api/v1/auth/login",
            json={"username": identifier, "password": "StrongPassword123!"},
        )
        assert login.status_code == 200, f"Login failed for identifier={identifier!r}"
        assert login.json()["data"]["user"]["username"] == "CaseUser_10"

    # Blank identifier or wrong password must return 401
    assert client.post("/api/v1/auth/login", json={"username": "   ", "password": "StrongPassword123!"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": "caseuser_10", "password": "WrongPassword!"}).status_code == 401

    # Inactive user must return 403
    assert client.post("/api/v1/auth/login", json={"username": "inactive_admin_rbac", "password": "AdminPass123!"}).status_code == 403


def test_auth_session_strict_gate_and_profile_details(rbac_client):
    client, _ = rbac_client

    # Strictly requires authentication (must not fall back to user #1)
    assert client.get("/api/v1/auth/session").status_code == 401
    assert (
        client.get("/api/v1/auth/session", headers={"Authorization": "Bearer bad-token"}).status_code
        == 401
    )

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "username": "NewScholar_01",
            "password": "StrongPassword123!",
            "full_name": "Ananya Rao",
            "email": "ananya@example.com",
            "course": "B.Tech Honors",
            "branch": "AI & Data Science",
            "year": "3rd Year",
            "semester": "5th Semester",
        },
    )
    assert reg.status_code == 200

    login = client.post(
        "/api/v1/auth/login",
        json={"username": "NewScholar_01", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    token = login.json()["data"]["access_token"]

    sess = client.get("/api/v1/auth/session", headers={"Authorization": f"Bearer {token}"})
    assert sess.status_code == 200
    data = sess.json()["data"]
    assert data["user"]["username"] == "NewScholar_01"
    assert data["user"]["full_name"] == "Ananya Rao"
    assert data["user"]["email"] == "ananya@example.com"
    assert data["user"]["role"] == "student"
    assert data["profile"]["name"] == "Ananya Rao"
    assert data["profile"]["course"] == "B.Tech Honors"
    assert data["profile"]["branch"] == "AI & Data Science"
    assert data["profile"]["year"] == "3rd Year"
    assert data["profile"]["semester"] == "5th Semester"
    assert "hashed_password" not in sess.text

    # Logout clears cookies so unauthenticated session check returns 401 again
    logout = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout.status_code == 200
    assert client.get("/api/v1/auth/session").status_code == 401


def test_admin_users_directory_returns_non_secret_accounts_only(rbac_client):
    client, _ = rbac_client

    admin_headers = {"Authorization": f"Bearer {create_access_token({'sub': 'admin_rbac'})}"}
    resp = client.get("/api/v1/auth/users", headers=admin_headers)
    assert resp.status_code == 200

    users = resp.json()["data"]
    usernames = {u["username"] for u in users}
    assert {"student_rbac", "admin_rbac"}.issubset(usernames)
    assert "hashed_password" not in resp.text
    for u in users:
        assert "hashed_password" not in u
        assert "password" not in u

