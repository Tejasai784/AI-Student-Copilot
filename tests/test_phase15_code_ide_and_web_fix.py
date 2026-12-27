"""Phase 15: Tests for Web Research Relevance Fix & Multi-Language Online Coding IDE."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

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
from services.code_execution_service import (
    _prepare_java_for_wandbox,
    execute_code,
    run_sample_test_cases,
)
from tools.web_research import _extract_keywords, _relevance_score, _select_diverse_sources


@pytest.fixture
def ide_client(tmp_path):
    db_file = tmp_path / "phase15_ide.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        ensure_default_user(db)
        user_a = User(
            username="coder_a",
            email="a@example.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Coder A",
            role="student",
            is_active=True,
        )
        user_b = User(
            username="coder_b",
            email="b@example.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Coder B",
            role="student",
            is_active=True,
        )
        db.add_all([user_a, user_b])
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


def test_web_research_quicksort_relevance_drops_unrelated_sorts():
    q = "explain about quick sorting briefly"
    kws = _extract_keywords(q)
    assert kws == ["quicksort"]

    bad_cocktail = {
        "title": "Cocktail shaker sort — Wikipedia",
        "url": "https://en.wikipedia.org/wiki/Cocktail_shaker_sort",
        "domain": "en.wikipedia.org",
        "snippet": "While it improves on bubble sort by more quickly moving items to the beginning...",
    }
    bad_topo = {
        "title": "Topological sorting — Wikipedia",
        "url": "https://en.wikipedia.org/wiki/Topological_sorting",
        "domain": "en.wikipedia.org",
        "snippet": "In computer science, a topological sort of a directed graph is a linear ordering...",
    }
    good_qs = {
        "title": "Quicksort — Wikipedia",
        "url": "https://en.wikipedia.org/wiki/Quicksort",
        "domain": "en.wikipedia.org",
        "snippet": "Quicksort is an efficient, general-purpose sorting algorithm using divide-and-conquer.",
    }

    assert _relevance_score(kws, bad_cocktail) == 0
    assert _relevance_score(kws, bad_topo) == 0
    assert _relevance_score(kws, good_qs) > 0

    selected = _select_diverse_sources(q, [bad_cocktail, bad_topo, good_qs], max_sources=4)
    assert len(selected) == 1
    assert selected[0]["title"] == "Quicksort — Wikipedia"


def test_code_languages_includes_all_11_required(ide_client):
    resp = ide_client.get("/api/v1/code/languages")
    assert resp.status_code == 200
    langs = resp.json()["data"]
    ids = {l["id"] for l in langs}
    expected = {"c", "cpp", "python", "java", "javascript", "html", "css", "rust", "go", "php", "sql"}
    assert expected.issubset(ids)
    assert len(ids) == 11


def test_sql_in_memory_execution_and_error_handling(ide_client):
    sql = (
        "CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT, price INTEGER);\n"
        "INSERT INTO items (name, price) VALUES ('Book', 300), ('Pen', 20);\n"
        "SELECT name, price FROM items ORDER BY price DESC;\n"
    )
    resp = ide_client.post("/api/v1/code/execute", json={"language": "sql", "code": sql, "stdin": ""})
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["ok"] is True
    assert data["status"] == "Accepted"
    assert "Book" in data["stdout"]
    assert "300" in data["stdout"]
    assert "Pen" in data["stdout"]

    bad_resp = ide_client.post("/api/v1/code/execute", json={"language": "sql", "code": "SELECT * FROM missing_tbl;", "stdin": ""})
    bad_data = bad_resp.json()["data"]
    assert bad_data["ok"] is False
    assert bad_data["status"] == "Runtime Error"
    assert "no such table" in bad_data["stderr"].lower()


def test_sql_test_cases_runner_and_preview_languages(ide_client):
    code = "SELECT name FROM users ORDER BY id;"
    tests = [
        {
            "id": "t1",
            "name": "Two rows",
            "input": "CREATE TABLE users (id INT, name TEXT); INSERT INTO users VALUES (1, 'Asha'), (2, 'Rohan');",
            "expected_output": "name\n-----\nAsha\nRohan",
        },
        {
            "id": "t2",
            "name": "Wrong expected",
            "input": "CREATE TABLE users (id INT, name TEXT); INSERT INTO users VALUES (1, 'Zara');",
            "expected_output": "name\n-----\nOther",
        },
    ]
    res = ide_client.post("/api/v1/code/test-cases/run", json={"language": "sql", "code": code, "test_cases": tests})
    assert res.status_code == 200
    report = res.json()["data"]
    assert report["total_count"] == 2
    assert report["passed_count"] == 1
    assert report["results"][0]["passed"] is True
    assert report["results"][1]["passed"] is False

    html_res = ide_client.post("/api/v1/code/execute", json={"language": "html", "code": "<h1>Hi</h1>", "stdin": ""})
    assert html_res.status_code == 200
    assert html_res.json()["data"]["is_preview"] is True
    assert html_res.json()["data"]["status"] == "Preview Ready"


def test_java_rewrite_and_remote_engine_routing(monkeypatch):
    assert _prepare_java_for_wandbox("public class Main {}") == "class Main {}"

    # 1. Judge0 priority when JUDGE0_API_URL is set
    monkeypatch.setenv("JUDGE0_API_URL", "https://judge0.example.com")
    fake_j0 = MagicMock()
    fake_j0.status_code = 200
    fake_j0.json.return_value = {
        "status": {"id": 3, "description": "Accepted"},
        "stdout": "42\n",
        "stderr": "",
        "compile_output": "",
        "time": "0.02",
        "memory": 4096,
    }
    with patch("services.code_execution_service.httpx.post", return_value=fake_j0) as mock_post:
        out = execute_code("c", "int main(){}", "21")
        assert out["ok"] is True
        assert out["engine_used"] == "Judge0 API"
        assert out["stdout"] == "42\n"
        assert out["memory_kb"] == 4096.0
        assert "judge0.example.com/submissions" in mock_post.call_args.args[0]

    # 2. Wandbox compilation error handling when Judge0 unset
    monkeypatch.delenv("JUDGE0_API_URL", raising=False)
    monkeypatch.delenv("JUDGE0_API_KEY", raising=False)
    fake_wb = MagicMock()
    fake_wb.status_code = 200
    fake_wb.json.return_value = {
        "status": "1",
        "program_output": "",
        "program_error": "",
        "compiler_error": "error: expected ';'",
        "compiler_output": "",
    }
    with patch("services.code_execution_service.httpx.post", return_value=fake_wb):
        out_err = execute_code("cpp", "int main(){ return 0 }", "")
        assert out_err["ok"] is False
        assert out_err["status"] == "Compilation Error"
        assert "expected ';'" in out_err["compile_output"]

    # 3. Compilation error short-circuits remaining test cases
    with patch("services.code_execution_service.httpx.post", return_value=fake_wb):
        t_rep = run_sample_test_cases(
            "cpp",
            "bad code",
            [{"id": "1", "name": "TC1", "input": "", "expected_output": "ok"}, {"id": "2", "name": "TC2", "input": "", "expected_output": "ok"}],
        )
        assert t_rep["compile_error"] != ""
        assert t_rep["total_count"] == 1
        assert t_rep["passed_count"] == 0


def test_saved_programs_crud_and_user_isolation(ide_client):
    hdr_a = {"Authorization": f"Bearer {create_access_token({'sub': 'coder_a'})}"}
    hdr_b = {"Authorization": f"Bearer {create_access_token({'sub': 'coder_b'})}"}

    # User A saves a program
    create_r = ide_client.post(
        "/api/v1/code/programs",
        headers=hdr_a,
        json={
            "title": "My Quicksort",
            "language": "python",
            "code": "print('quicksort')",
            "stdin": "",
            "test_cases": [{"id": "1", "name": "Basic", "input": "", "expected_output": "quicksort"}],
        },
    )
    assert create_r.status_code == 200
    prog_id = create_r.json()["data"]["id"]

    # User A lists and edits it
    list_a = ide_client.get("/api/v1/code/programs?language=python", headers=hdr_a).json()["data"]
    assert len(list_a) == 1
    assert list_a[0]["title"] == "My Quicksort"

    upd_r = ide_client.put(
        f"/api/v1/code/programs/{prog_id}",
        headers=hdr_a,
        json={"title": "Quicksort v2", "code": "print('v2')"},
    )
    assert upd_r.status_code == 200
    assert upd_r.json()["data"]["title"] == "Quicksort v2"

    # User B cannot see, read, update, or delete User A's program
    list_b = ide_client.get("/api/v1/code/programs", headers=hdr_b).json()["data"]
    assert list_b == []
    assert ide_client.get(f"/api/v1/code/programs/{prog_id}", headers=hdr_b).status_code == 403
    assert ide_client.put(f"/api/v1/code/programs/{prog_id}", headers=hdr_b, json={"title": "Hack"}).status_code == 403
    assert ide_client.delete(f"/api/v1/code/programs/{prog_id}", headers=hdr_b).status_code == 403

    # User A deletes cleanly
    assert ide_client.delete(f"/api/v1/code/programs/{prog_id}", headers=hdr_a).status_code == 200
    assert ide_client.get(f"/api/v1/code/programs/{prog_id}", headers=hdr_a).status_code == 404
