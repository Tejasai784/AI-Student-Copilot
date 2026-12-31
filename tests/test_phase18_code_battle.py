"""Phase 18: Code Battle Arena Tests (No Plagiarism Engine)."""
from __future__ import annotations

import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import backend.main as main_mod
from backend.deps import get_db_session
from backend.security import create_access_token, hash_password
from database.crud import ensure_default_user
from database.database import Base
from database.models import CodeBattleProblem, User
from services.code_battle_service import _verify_generated_problem_spec


@pytest.fixture
def battle_client(tmp_path):
    db_file = tmp_path / "phase18_code_battle.db"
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
        user_a = User(
            username="battler_a",
            email="ba@example.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Battler A",
            role="student",
            is_active=True,
        )
        user_b = User(
            username="battler_b",
            email="bb@example.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Battler B",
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
            yield client, SessionLocal
    finally:
        main_mod.app.dependency_overrides.clear()
        engine.dispose()


def test_catalog_seeds_checklist_and_online_problems(battle_client):
    client, _SessionLocal = battle_client
    r = client.get("/api/v1/code-battle/catalog")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["total_problems"] == 57
    assert data["by_difficulty"] == {"low": 25, "medium": 20, "high": 12}
    assert data["by_source"]["checklist"] >= 49
    assert data["by_source"]["online_classic"] == 8
    assert data["checklist_total"] == 57
    assert len(data["languages"]) == 8
    assert "plagiarism" not in str(data).lower()


def test_no_plagiarism_engine_or_module_exists():
    assert not os.path.exists("services/plagiarism_service.py")


def test_clean_problem_text_strips_latex_and_markdown_and_brand_labels(battle_client):
    from services.code_battle_service import _clean_problem_text, _neutralize_source_label

    raw = "### Problem\nGiven an array $A$ of size $N$ ($1 \\le N \\le 10^{5}$), compute **max** $A_{i} \\times 2$."
    cleaned = _clean_problem_text(raw)
    assert "$" not in cleaned
    assert "#" not in cleaned
    assert "**" not in cleaned
    assert "\\le" not in cleaned
    assert "\\times" not in cleaned
    assert "≤" in cleaned
    assert "×" in cleaned
    assert "10^5" in cleaned
    assert "A[i]" in cleaned

    assert "codechef" not in _neutralize_source_label("Online Classic · CodeChef Style").lower()
    assert "codechef" not in _neutralize_source_label("Online Classic · CodeChef/SPOJ").lower()

    client, _SessionLocal = battle_client
    start_r = client.post(
        "/api/v1/code-battle/attempts/start",
        json={"num_problems": 6, "difficulty": "low", "language": "python", "include_online": True},
    )
    assert start_r.status_code == 200
    assert "codechef" not in str(start_r.json()["data"]).lower()


def test_ai_generated_problem_verification_guard():
    good_spec = {
        "title": "Double Sum",
        "statement": "Print 2 * (a + b)",
        "sample_cases": [{"input": "2 3\n", "expected_output": "10"}],
        "hidden_cases": [
            {"input": "0 0\n", "expected_output": "0"},
            {"input": "-1 5\n", "expected_output": "8"},
        ],
        "reference_solution_python": "import sys\na,b=map(int,sys.stdin.read().split())\nprint(2*(a+b))",
    }
    bad_spec = {
        **good_spec,
        "hidden_cases": [
            {"input": "0 0\n", "expected_output": "999"},
            {"input": "-1 5\n", "expected_output": "8"},
        ],
    }
    assert _verify_generated_problem_spec(good_spec) is True
    assert _verify_generated_problem_spec(bad_spec) is False


def test_full_battle_lifecycle_grading_errors_integrity_and_isolation(battle_client):
    client, SessionLocal = battle_client
    hdr_a = {"Authorization": f"Bearer {create_access_token({'sub': 'battler_a'})}"}
    hdr_b = {"Authorization": f"Bearer {create_access_token({'sub': 'battler_b'})}"}

    # 1. Start a 3-problem LOW battle with online classics & anti-copy enabled
    start_r = client.post(
        "/api/v1/code-battle/attempts/start",
        headers=hdr_a,
        json={
            "num_problems": 3,
            "difficulty": "low",
            "language": "python",
            "include_online": True,
            "generation_mode": "smart_mix",
            "anti_copy_enabled": True,
        },
    )
    assert start_r.status_code == 200
    battle = start_r.json()["data"]
    assert battle["status"] == "IN_PROGRESS"
    assert battle["num_problems"] == 3
    assert battle["time_limit_seconds"] == 36 * 60
    assert battle["anti_copy_enabled"] is True
    assert "plagiarism" not in str(battle).lower()

    # Hidden test cases & reference solutions MUST stay redacted during active battle
    for p in battle["problems"]:
        assert "hidden_cases" not in p
        assert "reference_solution_python" not in p
        assert p["hidden_case_count"] >= 3
        assert len(p["sample_cases"]) >= 1

    attempt_id = battle["id"]
    p0, p1, p2 = battle["problems"]

    # 2. User B cannot access User A's battle
    assert client.get(f"/api/v1/code-battle/attempts/{attempt_id}", headers=hdr_b).status_code == 403

    # 3. Log anti-copy / tab-switch events
    ev1 = client.post(
        f"/api/v1/code-battle/attempts/{attempt_id}/integrity",
        headers=hdr_a,
        json={"event_type": "copy_blocked", "detail": "Ctrl+C"},
    )
    assert ev1.status_code == 200
    ev2 = client.post(
        f"/api/v1/code-battle/attempts/{attempt_id}/integrity",
        headers=hdr_a,
        json={"event_type": "tab_switch", "detail": "Left tab"},
    )
    assert ev2.json()["data"]["integrity_status"] == "WARNING"
    assert ev2.json()["data"]["counts"]["tab_switches"] == 1
    assert ev2.json()["data"]["counts"]["copy_blocks"] == 1

    # 4. Pull p0's verified reference solution so we test a real Accepted grading
    with SessionLocal() as db:
        p0_row = db.query(CodeBattleProblem).filter(CodeBattleProblem.id == p0["id"]).first()
        p0_sol = p0_row.reference_solution_python

    # 5. Save draft & run sample tests on p0 (Accepted) and p1 (buggy prompt output)
    assert client.put(
        f"/api/v1/code-battle/attempts/{attempt_id}/draft",
        headers=hdr_a,
        json={"problem_id": p0["id"], "language": "python", "code": p0_sol},
    ).status_code == 200

    sample_ok = client.post(
        f"/api/v1/code-battle/attempts/{attempt_id}/run-sample",
        headers=hdr_a,
        json={"problem_id": p0["id"], "language": "python", "code": p0_sol},
    )
    assert sample_ok.status_code == 200
    assert sample_ok.json()["data"]["passed_count"] == sample_ok.json()["data"]["total_count"]
    assert all(r["is_sample"] is True for r in sample_ok.json()["data"]["results"])

    # 6. Submit battle with:
    #    - p0: Accepted reference solution
    #    - p1: Wrong Answer printing an interactive prompt
    #    - p2: Runtime Error (ZeroDivisionError)
    sub_r = client.post(
        f"/api/v1/code-battle/attempts/{attempt_id}/submit",
        headers=hdr_a,
        json={
            "solutions": {
                str(p0["id"]): {"language": "python", "code": p0_sol},
                str(p1["id"]): {"language": "python", "code": "print('Enter number: 999999')"},
                str(p2["id"]): {"language": "python", "code": "x = 1 // 0\nprint(x)"},
            }
        },
    )
    assert sub_r.status_code == 200
    report = sub_r.json()["data"]
    assert report["status"] == "SUBMITTED"
    assert report["solved_count"] == 1
    assert report["total_score"] == 100.0
    assert report["max_score"] == 300.0

    subs_by_pid = {s["problem_id"]: s for s in report["submissions"]}
    assert subs_by_pid[p0["id"]]["verdict"] == "Accepted"
    assert subs_by_pid[p0["id"]]["passed_cases"] == subs_by_pid[p0["id"]]["total_cases"]
    assert subs_by_pid[p1["id"]]["verdict"] == "Wrong Answer"
    assert "prompt" in subs_by_pid[p1["id"]]["error_analysis"].lower()
    assert subs_by_pid[p2["id"]]["verdict"] == "Runtime Error"
    assert "zero" in subs_by_pid[p2["id"]]["error_analysis"].lower()

    # 7. Persisted in Battle History & Leaderboard
    hist = client.get("/api/v1/code-battle/attempts", headers=hdr_a).json()["data"]
    assert len(hist) == 1
    assert hist[0]["total_score"] == 100.0

    lb = client.get("/api/v1/code-battle/leaderboard").json()["data"]
    assert len(lb) == 1
    assert lb[0]["username"] == "battler_a"
    assert lb[0]["total_points"] == 100.0
