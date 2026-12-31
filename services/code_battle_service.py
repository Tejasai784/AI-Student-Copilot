"""Code Battle Business Logic Service.

Handles:
  - Curated competitive problem catalog (PDF checklist + online classics)
  - Live AI + Web-Enriched Online Problem Generation (auto-verified via Python execution)
  - Timed battle creation, draft autosaving, and anti-copy integrity event tracking
  - Server-side sample test runs & full hidden-test grading with error diagnosis
  - On-demand AI code/error analysis, battle history, and leaderboard
"""
from __future__ import annotations

import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.logging_config import logger
from database.models import (
    CodeBattleAttempt,
    CodeBattleIntegrityEvent,
    CodeBattleProblem,
    CodeBattleSubmission,
    User,
    utc_now,
)
from models.ai_provider import AIProviderManager, OfflineMockProvider
from services.code_battle_bank import (
    PDF_CHECKLIST_CATALOG,
    build_default_starter_templates,
    seed_code_battle_problems,
)
from services.code_execution_service import (
    SUPPORTED_LANGUAGES,
    _normalize_output,
    execute_code,
    is_local_interactive_enabled,
)
from services.error_diagnosis import diagnose_code_error
from tools.web_research import perform_live_web_research

EXECUTABLE_LANGUAGE_IDS = ["python", "c", "cpp", "java", "javascript", "rust", "go", "php"]

DIFFICULTY_META: Dict[str, Dict[str, Any]] = {
    "low": {
        "label": "Low (Basic / Warmup)",
        "points": 100,
        "minutes_per_problem": 12,
        "description": "Math logic, arrays, strings, binary search & foundational problem solving.",
    },
    "medium": {
        "label": "Medium (Core DSA)",
        "points": 200,
        "minutes_per_problem": 22,
        "description": "Two pointers, sliding window, hashing, monotonic stacks & dynamic programming.",
    },
    "high": {
        "label": "High (Hard / Competitive)",
        "points": 300,
        "minutes_per_problem": 32,
        "description": "Heaps, divide & conquer, LRU design, graphs, advanced DP & optimization.",
    },
}

_INTEGRITY_EVENT_FIELD_MAP = {
    "copy_blocked": "copy_block_count",
    "cut_blocked": "copy_block_count",
    "paste_blocked": "paste_block_count",
    "drop_blocked": "paste_block_count",
    "tab_switch": "tab_switch_count",
    "window_blur": "blur_count",
    "fullscreen_exit": "fullscreen_exit_count",
    "large_paste_burst": "large_paste_count",
}


def _safe_json_loads(raw: Optional[str], fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _compute_integrity_status(attempt: CodeBattleAttempt) -> str:
    serious = (attempt.tab_switch_count or 0) + (attempt.large_paste_count or 0) + (attempt.fullscreen_exit_count or 0)
    minor = (attempt.copy_block_count or 0) + (attempt.paste_block_count or 0) + (attempt.blur_count or 0)
    if serious >= 4 or (attempt.large_paste_count or 0) >= 2:
        return "FLAGGED"
    if serious >= 1 or minor >= 2:
        return "WARNING"
    return "CLEAN"


def _run_python_isolated_local(code: str, stdin_data: str, timeout_s: float = 3.0) -> Dict[str, Any]:
    """Isolated local Python fallback when remote Wandbox is unreachable in dev mode."""
    t0 = time.perf_counter()
    tmp_dir = tempfile.mkdtemp(prefix="asip_cb_")
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", code],
            input=stdin_data or "",
            text=True,
            capture_output=True,
            cwd=tmp_dir,
            timeout=timeout_s,
        )
        elapsed = round((time.perf_counter() - t0) * 1000, 1)
        ok = proc.returncode == 0
        return {
            "ok": ok,
            "language": "python",
            "engine_used": "Local Python Sandbox",
            "status": "Accepted" if ok else "Runtime Error",
            "stdout": proc.stdout or "",
            "stderr": proc.stderr or "",
            "compile_output": "",
            "exit_code": proc.returncode,
            "time_ms": elapsed,
            "memory_kb": None,
            "is_preview": False,
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "language": "python",
            "engine_used": "Local Python Sandbox",
            "status": "Time Limit Exceeded",
            "stdout": "",
            "stderr": f"Execution exceeded {timeout_s}s time limit.",
            "compile_output": "",
            "exit_code": 124,
            "time_ms": round(timeout_s * 1000, 1),
            "memory_kb": None,
            "is_preview": False,
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _execute_for_judge(language: str, code: str, stdin_data: str) -> Dict[str, Any]:
    """Executes code through the unified IDE engine with safe dev Python fallback if offline."""
    lang = (language or "python").strip().lower()
    if lang == "python" and is_local_interactive_enabled():
        # Prefer fast reliable local judge sandbox for Python in local dev so 5+ hidden cases grade rapidly
        return _run_python_isolated_local(code, stdin_data, timeout_s=3.0)
    res = execute_code(lang, code, stdin_data)
    if res.get("engine_used") == "unavailable" and lang == "python" and is_local_interactive_enabled():
        return _run_python_isolated_local(code, stdin_data, timeout_s=3.0)
    return res


def _verify_generated_problem_spec(spec: Dict[str, Any]) -> bool:
    """Runs the AI-generated Python reference solution against every sample & hidden test case."""
    ref_code = (spec.get("reference_solution_python") or "").strip()
    samples = spec.get("sample_cases") or []
    hidden = spec.get("hidden_cases") or []
    if not ref_code or len(samples) < 1 or len(hidden) < 2:
        return False
    for tc in list(samples) + list(hidden):
        exp = _normalize_output(str(tc.get("expected_output") or ""))
        if not exp:
            return False
        res = _run_python_isolated_local(ref_code, str(tc.get("input") or ""), timeout_s=2.5)
        if not res.get("ok"):
            return False
        got = _normalize_output(res.get("stdout") or "")
        if got != exp:
            return False
    return True


_LATEX_REPLACEMENTS = [
    (r"\\leq\b|\\le\b", "≤"),
    (r"\\geq\b|\\ge\b", "≥"),
    (r"\\neq\b|\\ne\b", "≠"),
    (r"\\times\b", "×"),
    (r"\\cdot\b", "·"),
    (r"\\dots\b|\\ldots\b|\\cdots\b", "..."),
    (r"\\in\b", "∈"),
    (r"\\notin\b", "∉"),
    (r"\\infty\b", "∞"),
    (r"\\rightarrow\b|\\to\b", "→"),
    (r"\\leftarrow\b", "←"),
    (r"\\leftrightarrow\b", "↔"),
    (r"\\pm\b", "±"),
    (r"\\lfloor\b", "⌊"),
    (r"\\rfloor\b", "⌋"),
    (r"\\lceil\b", "⌈"),
    (r"\\rceil\b", "⌉"),
    (r"\\sum\b", "∑"),
    (r"\\prod\b", "∏"),
    (r"\\sqrt\s*\{([^{}]+)\}", r"√(\1)"),
    (r"\\text\s*\{([^{}]+)\}", r"\1"),
    (r"\\mathrm\s*\{([^{}]+)\}", r"\1"),
    (r"\\mathbf\s*\{([^{}]+)\}", r"\1"),
    (r"\\mathit\s*\{([^{}]+)\}", r"\1"),
    (r"\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}", r"(\1)/(\2)"),
    (r"\\bmod\b|\\mod\b", "mod"),
    (r"\\%", "%"),
]


def _clean_problem_text(raw: Any) -> str:
    """Strips raw LaTeX ($...$, \\le, etc.) and Markdown symbols (#, ##, **, __) into crisp Unicode text."""
    text = str(raw or "")
    if not text:
        return ""
    text = text.replace("\r\n", "\n")

    # Remove display/inline LaTeX wrappers ($...$, $$...$$, \(...\), \[...\])
    text = text.replace("$$", "").replace("\\(", "").replace("\\)", "").replace("\\[", "").replace("\\]", "")

    # Convert common LaTeX commands to crisp Unicode
    for pat, repl in _LATEX_REPLACEMENTS:
        text = re.sub(pat, repl, text)

    # Simplify braced subscripts/superscripts like 10^{5} -> 10^5, A_{i} -> A[i]
    text = re.sub(r"\^\{([^{}]+)\}", r"^\1", text)
    text = re.sub(r"([A-Za-z])_\{([^{}]+)\}", r"\1[\2]", text)
    text = re.sub(r"([A-Za-z])_([A-Za-z0-9])\b", r"\1[\2]", text)

    # Unwrap paired inline LaTeX math blocks like "$1 ≤ N ≤ 10^5$" or "$A$" while keeping currency like "$50 and $100"
    text = re.sub(r"\$(?!\s)([^$\n]*?\S)\$(?!\d)", r"\1", text)
    # Strip any remaining lone math $ marker (not simple currency like "$50")
    text = re.sub(r"\$(?!\d+(?:\.\d+)?(?:\s|[.,;!?)]|$))", "", text)
    text = re.sub(r"\$(?=\d+[^A-Za-z0-9.,;!?)\n]*[≤≥≠<>=^+\-×÷])", "", text)

    # Strip Markdown heading hashes (# Title, ### Constraints) and bold/italic markers
    text = re.sub(r"(?m)^\s*#{1,6}\s+", "", text)
    text = re.sub(r"\*\*([^\n*]+?)\*\*", r"\1", text)
    text = re.sub(r"__([^\n_]+?)__", r"\1", text)
    text = re.sub(r"`([^`\n]+?)`", r"\1", text)
    # Remove stray inline '### ' or '## ' left inside a single line
    text = re.sub(r"(?<!\w)#{2,6}\s*", "", text)
    # Collapse excess spaces per line while preserving newlines
    cleaned_lines = [re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in text.split("\n")]
    return "\n".join(cleaned_lines).strip()


def _neutralize_source_label(label: Optional[str]) -> str:
    txt = str(label or "Curated Problem").strip()
    txt = re.sub(r"codechef\s*/\s*spoj", "Binary Search", txt, flags=re.I)
    txt = re.sub(r"codechef\s*/\s*lc", "Dynamic Programming", txt, flags=re.I)
    txt = re.sub(r"codechef\s*style", "Competitive", txt, flags=re.I)
    txt = re.sub(r"codechef", "Competitive", txt, flags=re.I)
    return re.sub(r"\s{2,}", " ", txt).strip()


def _try_generate_online_ai_problem(
    db: Session,
    difficulty: str,
    user_id: int,
    existing_titles: List[str],
    preferred_provider: Optional[str] = None,
) -> Optional[CodeBattleProblem]:
    """Fetches online CP inspiration via web research and drafts 1 verified competitive challenge."""
    mgr = AIProviderManager()
    active = mgr.get_active_provider(preferred=preferred_provider)
    if isinstance(active, OfflineMockProvider):
        return None

    diff_label = {"low": "Easy beginner", "medium": "Medium DSA", "high": "Hard competitive programming"}[difficulty]
    web_query = f"competitive programming {diff_label} logical thinking coding problem stdin stdout"
    web_context = ""
    source_url: Optional[str] = None
    try:
        web_res = perform_live_web_research(web_query, max_results=3, fetch_pages=False)
        sources = web_res.get("sources") or []
        if sources:
            source_url = sources[0].get("url")
            web_context = "\n".join(
                f"- {s.get('title')} ({s.get('domain')}): {(s.get('excerpt') or '')[:220]}"
                for s in sources[:3]
            )
    except Exception as exc:
        logger.debug(f"Code Battle web inspiration skipped: {exc}")

    avoid_str = ", ".join(existing_titles[:25])
    prompt = (
        f"Design ONE original, self-contained competitive programming problem at difficulty '{difficulty}' ({diff_label}) "
        "focused on logical thinking, problem solving, and edge-case code analysis.\n"
        f"DO NOT duplicate any of these titles: {avoid_str}.\n"
        "DO NOT mention any external contest platform names (like CodeChef, LeetCode, Codeforces, HackerRank).\n"
    )
    if web_context:
        prompt += f"\nOptional inspiration from recent web results:\n{web_context}\n"

    prompt += (
        "\nFORMATTING RULE (VERY IMPORTANT):\n"
        "- Write clean plain text with Unicode math symbols (≤, ≥, ≠, ×, →, ∈) — NEVER use LaTeX `$...$`, `\\le`, `\\ge`, `\\times`, etc.\n"
        "- NEVER use Markdown symbols like `#`, `##`, `###`, `**`, or backticks inside JSON string fields.\n"
        "- Write array elements like A[i] and powers like 10^5.\n"
        "\nReturn ONLY a valid JSON object (no markdown fences, no commentary) with these exact keys:\n"
        "{\n"
        '  "title": "Short catchy title",\n'
        '  "topic": "e.g. Greedy / Arrays / Sliding Window / DP / Strings / Math",\n'
        '  "statement": "Clear problem story & exact requirement in plain text (no $ or # symbols)",\n'
        '  "input_format": "Exact stdin format in plain text",\n'
        '  "output_format": "Exact stdout format (no interactive prompts)",\n'
        '  "constraints": "e.g. 1 ≤ N ≤ 10^5",\n'
        '  "sample_cases": [{"input": "...", "expected_output": "...", "explanation": "..."}, {"input": "...", "expected_output": "...", "explanation": "..."}],\n'
        '  "hidden_cases": [{"input": "...", "expected_output": "..."}, {"input": "...", "expected_output": "..."}, {"input": "...", "expected_output": "..."}],\n'
        '  "reference_solution_python": "Complete standalone Python 3 script reading sys.stdin and printing ONLY the answer",\n'
        '  "complexity_hint": "Time: O(...), Space: O(...)",\n'
        '  "editorial_hint": "Concise approach hint"\n'
        "}\n"
        "CRITICAL: Test cases MUST be small enough to verify instantaneously and MUST match reference_solution_python output character-for-character."
    )

    try:
        raw_text, _prov, _model, _fb = mgr.generate_text_with_resilience(
            prompt=prompt,
            system_instruction=(
                "You are a competitive programming problem setter. "
                "Return strict valid JSON only. Never use LaTeX ($) or Markdown (#, **, backticks) inside problem text fields, "
                "and never reference third-party contest site names."
            ),
            temperature=0.55,
            max_tokens=1800,
            preferred=preferred_provider,
        )
        m = re.search(r"\{[\s\S]*\}", raw_text or "")
        if not m:
            return None
        spec = json.loads(m.group(0))
        if not isinstance(spec, dict) or not spec.get("title") or not spec.get("statement"):
            return None
        if not _verify_generated_problem_spec(spec):
            logger.info(f"Rejected unverified AI Code Battle problem: {spec.get('title')}")
            return None

        cleaned_samples = [
            {
                "input": str(tc.get("input") or ""),
                "expected_output": str(tc.get("expected_output") or ""),
                "explanation": _clean_problem_text(tc.get("explanation") or ""),
            }
            for tc in spec["sample_cases"][:2]
        ]

        meta = DIFFICULTY_META[difficulty]
        code = f"CB-AI-{difficulty[0].upper()}-{uuid.uuid4().hex[:5].upper()}"
        row = CodeBattleProblem(
            code=code,
            title=_clean_problem_text(spec["title"])[:180],
            difficulty=difficulty,
            topic=_clean_problem_text(spec.get("topic") or "Logical Thinking")[:80],
            source="ai_web",
            source_label="AI + Online Challenge",
            source_url=source_url,
            points=meta["points"],
            time_limit_ms=2000 if difficulty != "high" else 3000,
            memory_limit_mb=256,
            recommended_minutes=meta["minutes_per_problem"],
            statement=_clean_problem_text(spec["statement"]),
            input_format=_clean_problem_text(spec.get("input_format") or "Standard input."),
            output_format=_clean_problem_text(spec.get("output_format") or "Standard output."),
            constraints=_clean_problem_text(spec.get("constraints") or "See statement."),
            sample_cases_json=json.dumps(cleaned_samples, ensure_ascii=False),
            hidden_cases_json=json.dumps(spec["hidden_cases"][:4], ensure_ascii=False),
            starter_templates_json=json.dumps(build_default_starter_templates(), ensure_ascii=False),
            reference_solution_python=str(spec["reference_solution_python"]).strip() + "\n",
            complexity_hint=_clean_problem_text(spec.get("complexity_hint") or "")[:180] or None,
            editorial_hint=_clean_problem_text(spec.get("editorial_hint") or "") or None,
            created_by_user_id=user_id,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        logger.info(f"Verified & saved AI+Online Code Battle problem {row.code}: {row.title}")
        return row
    except Exception as exc:
        logger.warning(f"AI+Online Code Battle generation skipped cleanly: {exc}")
        return None


def serialize_problem_public(prob: CodeBattleProblem, reveal_editorial: bool = False) -> Dict[str, Any]:
    """Serializes a problem safely (hidden test cases and reference solutions are NEVER exposed during battle)."""
    raw_samples = _safe_json_loads(prob.sample_cases_json, [])
    samples = [
        {
            **tc,
            "explanation": _clean_problem_text(tc.get("explanation")) if tc.get("explanation") else "",
        }
        for tc in raw_samples
    ]
    hidden = _safe_json_loads(prob.hidden_cases_json, [])
    starters = _safe_json_loads(prob.starter_templates_json, {}) or build_default_starter_templates()
    payload: Dict[str, Any] = {
        "id": prob.id,
        "code": prob.code,
        "title": _clean_problem_text(prob.title),
        "difficulty": prob.difficulty,
        "topic": _clean_problem_text(prob.topic),
        "source": prob.source,
        "source_label": _neutralize_source_label(prob.source_label or prob.source),
        "source_url": prob.source_url,
        "points": prob.points,
        "time_limit_ms": prob.time_limit_ms,
        "memory_limit_mb": prob.memory_limit_mb,
        "recommended_minutes": prob.recommended_minutes,
        "statement": _clean_problem_text(prob.statement),
        "input_format": _clean_problem_text(prob.input_format),
        "output_format": _clean_problem_text(prob.output_format),
        "constraints": _clean_problem_text(prob.constraints),
        "sample_cases": samples,
        "hidden_case_count": len(hidden),
        "total_case_count": len(samples) + len(hidden),
        "starter_templates": starters,
        "complexity_hint": _clean_problem_text(prob.complexity_hint) if (reveal_editorial and prob.complexity_hint) else None,
        "editorial_hint": _clean_problem_text(prob.editorial_hint) if (reveal_editorial and prob.editorial_hint) else None,
    }
    return payload


def get_catalog_summary(db: Session, user_id: int) -> Dict[str, Any]:
    """Returns problem bank counts, PDF checklist coverage, executable languages, and user battle stats."""
    seed_code_battle_problems(db)
    problems = db.query(CodeBattleProblem).all()

    by_difficulty = {"low": 0, "medium": 0, "high": 0}
    by_source = {"checklist": 0, "online_classic": 0, "ai_web": 0}
    for p in problems:
        if p.difficulty in by_difficulty:
            by_difficulty[p.difficulty] += 1
        by_source[p.source] = by_source.get(p.source, 0) + 1

    attempts = (
        db.query(CodeBattleAttempt)
        .filter(CodeBattleAttempt.user_id == user_id, CodeBattleAttempt.status.in_(["SUBMITTED", "EXPIRED"]))
        .all()
    )
    solved_prob_ids = {
        row[0]
        for row in db.query(CodeBattleSubmission.problem_id)
        .filter(CodeBattleSubmission.user_id == user_id, CodeBattleSubmission.verdict == "Accepted")
        .distinct()
        .all()
    }
    solved_codes = {
        p.code for p in problems if p.id in solved_prob_ids
    }
    avg_accuracy = round(sum(a.accuracy for a in attempts) / len(attempts), 1) if attempts else 0.0
    best_score = round(max((a.total_score for a in attempts), default=0.0), 1)

    checklist_items = [
        {
            **item,
            "runnable": bool(item["problem_code"]),
            "solved": bool(item["problem_code"] and item["problem_code"] in solved_codes),
        }
        for item in PDF_CHECKLIST_CATALOG
    ]

    languages = [
        {
            "id": lid,
            "label": SUPPORTED_LANGUAGES[lid]["label"],
            "version_label": SUPPORTED_LANGUAGES[lid]["version_label"],
            "monaco_language": SUPPORTED_LANGUAGES[lid]["monaco_language"],
            "extension": SUPPORTED_LANGUAGES[lid]["extension"],
        }
        for lid in EXECUTABLE_LANGUAGE_IDS
        if lid in SUPPORTED_LANGUAGES
    ]

    return {
        "total_problems": len(problems),
        "by_difficulty": by_difficulty,
        "by_source": by_source,
        "difficulty_meta": DIFFICULTY_META,
        "languages": languages,
        "checklist_total": len(PDF_CHECKLIST_CATALOG),
        "checklist_items": checklist_items,
        "user_stats": {
            "battles_completed": len(attempts),
            "problems_solved": len(solved_prob_ids),
            "best_score": best_score,
            "avg_accuracy": avg_accuracy,
        },
    }


def start_battle(
    db: Session,
    *,
    user_id: int,
    num_problems: int,
    difficulty: str,
    language: str = "python",
    include_online: bool = True,
    generation_mode: str = "smart_mix",
    anti_copy_enabled: bool = True,
    custom_time_minutes: Optional[int] = None,
    preferred_provider: Optional[str] = None,
    commit: bool = True,
) -> Dict[str, Any]:
    """Creates a timed Code Battle selecting checklist + online problems (with optional AI+Web problem)."""
    seed_code_battle_problems(db)
    diff = (difficulty or "low").strip().lower()
    if diff not in DIFFICULTY_META:
        raise ValueError("Difficulty must be 'low', 'medium', or 'high'.")
    lang = (language or "python").strip().lower()
    if lang not in EXECUTABLE_LANGUAGE_IDS:
        raise ValueError(f"Unsupported Code Battle language '{language}'.")

    count = max(1, min(6, int(num_problems or 2)))
    gen_mode = "ai_online" if generation_mode == "ai_online" else "smart_mix"

    pool = db.query(CodeBattleProblem).filter(CodeBattleProblem.difficulty == diff).all()
    if not include_online:
        filtered = [p for p in pool if p.source == "checklist"]
        if len(filtered) >= count:
            pool = filtered

    if not pool:
        raise ValueError(f"No problems available for difficulty '{diff}'.")

    # Prioritize unsolved problems first so repeated battles feel fresh!
    solved_ids = {
        row[0]
        for row in db.query(CodeBattleSubmission.problem_id)
        .filter(CodeBattleSubmission.user_id == user_id, CodeBattleSubmission.verdict == "Accepted")
        .distinct()
        .all()
    }
    unsolved_check = [p for p in pool if p.source == "checklist" and p.id not in solved_ids]
    unsolved_online = [p for p in pool if p.source in ("online_classic", "ai_web") and p.id not in solved_ids]
    solved_rest = [p for p in pool if p.id in solved_ids]
    random.shuffle(unsolved_check)
    random.shuffle(unsolved_online)
    random.shuffle(solved_rest)

    chosen: List[CodeBattleProblem] = []
    if include_online and gen_mode == "ai_online":
        ai_prob = _try_generate_online_ai_problem(
            db,
            difficulty=diff,
            user_id=user_id,
            existing_titles=[p.title for p in pool],
            preferred_provider=preferred_provider,
        )
        if ai_prob:
            chosen.append(ai_prob)

    # Blend online classics alongside checklist items for balanced logical + interview prep
    if include_online and unsolved_online and len(chosen) < count:
        target_online = 1 if count <= 2 else min(len(unsolved_online), max(1, count // 2))
        for p in unsolved_online:
            if len(chosen) >= count or len([c for c in chosen if c.source in ("online_classic", "ai_web")]) >= target_online:
                break
            if p.id not in {c.id for c in chosen}:
                chosen.append(p)

    for bucket in (unsolved_check, unsolved_online, solved_rest):
        for p in bucket:
            if len(chosen) >= count:
                break
            if p.id not in {c.id for c in chosen}:
                chosen.append(p)

    chosen = chosen[:count]
    meta = DIFFICULTY_META[diff]
    default_minutes = count * meta["minutes_per_problem"]
    total_minutes = (
        max(5, min(240, int(custom_time_minutes)))
        if custom_time_minutes
        else default_minutes
    )
    time_limit_seconds = total_minutes * 60
    now = utc_now()
    deadline = now + timedelta(seconds=time_limit_seconds)
    max_score = float(sum(p.points for p in chosen))

    diff_title = {"low": "Basic", "medium": "Medium", "high": "Hard"}[diff]
    attempt = CodeBattleAttempt(
        user_id=user_id,
        title=f"Code Battle · {diff_title} ({len(chosen)} Problems)",
        difficulty=diff,
        num_problems=len(chosen),
        language=lang,
        include_online=bool(include_online),
        generation_mode=gen_mode,
        anti_copy_enabled=bool(anti_copy_enabled),
        time_limit_seconds=time_limit_seconds,
        started_at=now,
        deadline_at=deadline,
        status="IN_PROGRESS",
        problem_ids_json=json.dumps([p.id for p in chosen]),
        drafts_json="{}",
        max_score=max_score,
        integrity_status="CLEAN",
    )
    db.add(attempt)
    if commit:
        db.commit()
        db.refresh(attempt)
    else:
        db.flush()

    return get_attempt_detail(db, attempt.id, user_id)


def _load_attempt_problems(db: Session, attempt: CodeBattleAttempt) -> List[CodeBattleProblem]:
    ids = _safe_json_loads(attempt.problem_ids_json, [])
    if not ids:
        return []
    rows = db.query(CodeBattleProblem).filter(CodeBattleProblem.id.in_(ids)).all()
    by_id = {r.id: r for r in rows}
    return [by_id[pid] for pid in ids if pid in by_id]


def get_attempt_detail(db: Session, attempt_id: int, user_id: int) -> Dict[str, Any]:
    attempt = db.query(CodeBattleAttempt).filter(CodeBattleAttempt.id == attempt_id).first()
    if not attempt:
        raise ValueError("Code Battle attempt not found.")
    if attempt.user_id != user_id and user_id != 1:
        raise PermissionError("Not authorized to view this Code Battle.")

    problems = _load_attempt_problems(db, attempt)
    is_finished = attempt.status in ("SUBMITTED", "EXPIRED")
    submissions = (
        db.query(CodeBattleSubmission)
        .filter(CodeBattleSubmission.attempt_id == attempt.id)
        .all()
    )
    sub_by_prob = {s.problem_id: s for s in submissions}

    integrity_events = (
        db.query(CodeBattleIntegrityEvent)
        .filter(CodeBattleIntegrityEvent.attempt_id == attempt.id)
        .order_by(CodeBattleIntegrityEvent.created_at.desc())
        .limit(50)
        .all()
    )

    now_utc = datetime.now(timezone.utc)
    dl_utc = _as_utc(attempt.deadline_at)
    remaining_seconds = max(0, int((dl_utc - now_utc).total_seconds())) if dl_utc and not is_finished else 0

    return {
        "id": attempt.id,
        "title": attempt.title,
        "difficulty": attempt.difficulty,
        "num_problems": attempt.num_problems,
        "language": attempt.language,
        "include_online": attempt.include_online,
        "generation_mode": attempt.generation_mode,
        "anti_copy_enabled": attempt.anti_copy_enabled,
        "time_limit_seconds": attempt.time_limit_seconds,
        "remaining_seconds": remaining_seconds,
        "started_at": attempt.started_at.isoformat() if attempt.started_at else None,
        "deadline_at": attempt.deadline_at.isoformat() if attempt.deadline_at else None,
        "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
        "duration_seconds": attempt.duration_seconds,
        "status": attempt.status,
        "total_score": round(attempt.total_score, 1),
        "max_score": round(attempt.max_score, 1),
        "accuracy": round(attempt.accuracy, 1),
        "solved_count": attempt.solved_count,
        "integrity_status": attempt.integrity_status,
        "integrity_counts": {
            "tab_switches": attempt.tab_switch_count,
            "window_blurs": attempt.blur_count,
            "copy_blocks": attempt.copy_block_count,
            "paste_blocks": attempt.paste_block_count,
            "large_paste_bursts": attempt.large_paste_count,
            "fullscreen_exits": attempt.fullscreen_exit_count,
        },
        "integrity_events": [
            {
                "id": ev.id,
                "event_type": ev.event_type,
                "detail": ev.detail,
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
            }
            for ev in integrity_events
        ],
        "drafts": _safe_json_loads(attempt.drafts_json, {}),
        "problems": [serialize_problem_public(p, reveal_editorial=is_finished) for p in problems],
        "submissions": [
            {
                "id": s.id,
                "problem_id": s.problem_id,
                "language": s.language,
                "code": s.code,
                "verdict": s.verdict,
                "passed_cases": s.passed_cases,
                "total_cases": s.total_cases,
                "score": round(s.score, 1),
                "max_score": round(s.max_score, 1),
                "time_ms": round(s.time_ms, 1),
                "compile_output": s.compile_output or "",
                "stderr": s.stderr or "",
                "error_analysis": s.error_analysis or "",
                "test_results": _safe_json_loads(s.test_results_json, []),
                "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
            }
            for p in problems
            if (s := sub_by_prob.get(p.id)) is not None
        ],
    }


def save_attempt_draft(
    db: Session,
    *,
    attempt_id: int,
    user_id: int,
    problem_id: int,
    language: str,
    code: str,
) -> Dict[str, Any]:
    attempt = db.query(CodeBattleAttempt).filter(CodeBattleAttempt.id == attempt_id).first()
    if not attempt:
        raise ValueError("Code Battle attempt not found.")
    if attempt.user_id != user_id:
        raise PermissionError("Not authorized.")
    if attempt.status != "IN_PROGRESS":
        return {"saved": False, "status": attempt.status}

    drafts = _safe_json_loads(attempt.drafts_json, {})
    drafts[str(problem_id)] = {"language": language, "code": code}
    attempt.drafts_json = json.dumps(drafts, ensure_ascii=False)
    db.commit()
    return {"saved": True, "problem_id": problem_id, "language": language}


def log_integrity_event(
    db: Session,
    *,
    attempt_id: int,
    user_id: int,
    event_type: str,
    detail: Optional[str] = None,
) -> Dict[str, Any]:
    attempt = db.query(CodeBattleAttempt).filter(CodeBattleAttempt.id == attempt_id).first()
    if not attempt:
        raise ValueError("Code Battle attempt not found.")
    if attempt.user_id != user_id:
        raise PermissionError("Not authorized.")
    if attempt.status != "IN_PROGRESS":
        return {"recorded": False, "integrity_status": attempt.integrity_status}

    ev_type = (event_type or "").strip().lower()[:40]
    ev = CodeBattleIntegrityEvent(
        attempt_id=attempt.id,
        user_id=user_id,
        event_type=ev_type,
        detail=(detail or "")[:280] or None,
    )
    db.add(ev)

    field = _INTEGRITY_EVENT_FIELD_MAP.get(ev_type)
    if field:
        setattr(attempt, field, int(getattr(attempt, field) or 0) + 1)
    attempt.integrity_status = _compute_integrity_status(attempt)
    db.commit()

    return {
        "recorded": True,
        "event_type": ev_type,
        "integrity_status": attempt.integrity_status,
        "counts": {
            "tab_switches": attempt.tab_switch_count,
            "window_blurs": attempt.blur_count,
            "copy_blocks": attempt.copy_block_count,
            "paste_blocks": attempt.paste_block_count,
            "large_paste_bursts": attempt.large_paste_count,
            "fullscreen_exits": attempt.fullscreen_exit_count,
        },
    }


def run_sample_tests_for_problem(
    db: Session,
    *,
    attempt_id: int,
    user_id: int,
    problem_id: int,
    language: str,
    code: str,
) -> Dict[str, Any]:
    """Runs submitted code strictly against visible sample test cases (never leaks hidden tests)."""
    attempt = db.query(CodeBattleAttempt).filter(CodeBattleAttempt.id == attempt_id).first()
    if not attempt:
        raise ValueError("Code Battle attempt not found.")
    if attempt.user_id != user_id:
        raise PermissionError("Not authorized.")

    allowed_ids = _safe_json_loads(attempt.problem_ids_json, [])
    if problem_id not in allowed_ids:
        raise ValueError("Problem does not belong to this Code Battle.")

    prob = db.query(CodeBattleProblem).filter(CodeBattleProblem.id == problem_id).first()
    if not prob:
        raise ValueError("Problem not found.")

    lang = (language or attempt.language).strip().lower()
    if lang not in EXECUTABLE_LANGUAGE_IDS:
        raise ValueError(f"Unsupported language '{language}'.")

    samples = _safe_json_loads(prob.sample_cases_json, [])
    results = []
    passed_count = 0
    compile_error = ""
    engine_used = ""

    for idx, tc in enumerate(samples, start=1):
        res = _execute_for_judge(lang, code, tc.get("input") or "")
        engine_used = res.get("engine_used") or engine_used
        if res.get("status") == "Compilation Error" and res.get("compile_output"):
            compile_error = res["compile_output"]
            diag = diagnose_code_error(lang, "Compilation Error", compile_output=compile_error)
            results.append({
                "index": idx,
                "name": f"Sample {idx}",
                "is_sample": True,
                "input": tc.get("input") or "",
                "expected_output": tc.get("expected_output") or "",
                "actual_output": "",
                "stderr": compile_error,
                "passed": False,
                "status": "Compilation Error",
                "time_ms": res.get("time_ms", 0.0),
                "diagnosis": diag,
            })
            break

        exp_norm = _normalize_output(tc.get("expected_output") or "")
        got_norm = _normalize_output(res.get("stdout") or "")
        ok = bool(res.get("ok")) and got_norm == exp_norm
        if ok:
            passed_count += 1
        verdict = "Passed" if ok else ("Wrong Answer" if res.get("ok") else res.get("status", "Runtime Error"))
        diag = (
            ""
            if ok
            else diagnose_code_error(
                lang,
                verdict,
                compile_output=res.get("compile_output") or "",
                stderr=res.get("stderr") or "",
                expected_sample=exp_norm,
                actual_sample=got_norm,
            )
        )
        results.append({
            "index": idx,
            "name": f"Sample {idx}",
            "is_sample": True,
            "input": tc.get("input") or "",
            "expected_output": tc.get("expected_output") or "",
            "actual_output": res.get("stdout") or "",
            "stderr": res.get("stderr") or "",
            "passed": ok,
            "status": verdict,
            "time_ms": res.get("time_ms", 0.0),
            "diagnosis": diag,
        })

    return {
        "problem_id": problem_id,
        "language": lang,
        "engine_used": engine_used,
        "passed_count": passed_count,
        "total_count": len(results),
        "compile_error": compile_error,
        "results": results,
    }


def _is_untouched_starter(code: str, lang: str, starters: Dict[str, str]) -> bool:
    clean = (code or "").strip()
    if not clean:
        return True
    st = (starters.get(lang) or "").strip()
    return clean == st


def submit_battle(
    db: Session,
    *,
    attempt_id: int,
    user_id: int,
    solutions: Dict[str, Dict[str, str]],
    timed_out: bool = False,
) -> Dict[str, Any]:
    """Compiles, grades every problem against sample + hidden tests, diagnoses errors, and persists results."""
    attempt = db.query(CodeBattleAttempt).filter(CodeBattleAttempt.id == attempt_id).first()
    if not attempt:
        raise ValueError("Code Battle attempt not found.")
    if attempt.user_id != user_id:
        raise PermissionError("Not authorized.")
    if attempt.status in ("SUBMITTED", "EXPIRED"):
        return get_attempt_detail(db, attempt.id, user_id)

    problems = _load_attempt_problems(db, attempt)
    drafts = _safe_json_loads(attempt.drafts_json, {})

    total_score = 0.0
    max_score = 0.0
    solved_count = 0

    for prob in problems:
        pid_key = str(prob.id)
        entry = solutions.get(pid_key) or drafts.get(pid_key) or {}
        lang = str(entry.get("language") or attempt.language).strip().lower()
        if lang not in EXECUTABLE_LANGUAGE_IDS:
            lang = attempt.language
        code = str(entry.get("code") or "")
        starters = _safe_json_loads(prob.starter_templates_json, {}) or build_default_starter_templates()
        samples = _safe_json_loads(prob.sample_cases_json, [])
        hidden = _safe_json_loads(prob.hidden_cases_json, [])
        all_cases = [
            {"is_sample": True, "name": f"Sample {i + 1}", **tc} for i, tc in enumerate(samples)
        ] + [
            {"is_sample": False, "name": f"Hidden {i + 1}", **tc} for i, tc in enumerate(hidden)
        ]
        max_score += float(prob.points)

        if _is_untouched_starter(code, lang, starters):
            sub = CodeBattleSubmission(
                attempt_id=attempt.id,
                problem_id=prob.id,
                user_id=user_id,
                language=lang,
                code=code,
                verdict="Not Attempted",
                passed_cases=0,
                total_cases=len(all_cases),
                score=0.0,
                max_score=float(prob.points),
                time_ms=0.0,
                compile_output="",
                stderr="",
                error_analysis="No solution was submitted for this problem.",
                test_results_json="[]",
            )
            db.add(sub)
            continue

        test_results: List[Dict[str, Any]] = []
        passed_cases = 0
        total_time_ms = 0.0
        compile_out = ""
        first_stderr = ""
        first_expected = ""
        first_actual = ""
        overall_verdict = "Accepted"

        for idx, tc in enumerate(all_cases, start=1):
            res = _execute_for_judge(lang, code, tc.get("input") or "")
            total_time_ms += float(res.get("time_ms") or 0.0)
            st = res.get("status") or "Runtime Error"

            if res.get("engine_used") == "unavailable":
                overall_verdict = "Execution Unavailable"
                first_stderr = res.get("stderr") or "Compiler sandbox unreachable."
                test_results.append({
                    "index": idx,
                    "name": tc["name"],
                    "is_sample": tc["is_sample"],
                    "passed": False,
                    "status": "Execution Unavailable",
                    "time_ms": 0.0,
                    "stderr": first_stderr,
                })
                break

            if st == "Compilation Error" and res.get("compile_output"):
                compile_out = res["compile_output"]
                overall_verdict = "Compilation Error"
                test_results.append({
                    "index": idx,
                    "name": tc["name"],
                    "is_sample": tc["is_sample"],
                    "passed": False,
                    "status": "Compilation Error",
                    "time_ms": res.get("time_ms", 0.0),
                    "stderr": compile_out,
                })
                break

            exp_norm = _normalize_output(tc.get("expected_output") or "")
            got_norm = _normalize_output(res.get("stdout") or "")
            ok = bool(res.get("ok")) and got_norm == exp_norm
            if ok:
                passed_cases += 1
                case_status = "Passed"
            else:
                case_status = "Wrong Answer" if res.get("ok") else st
                if overall_verdict == "Accepted":
                    overall_verdict = case_status
                if not first_stderr and res.get("stderr"):
                    first_stderr = res["stderr"]
                if not first_expected:
                    first_expected = exp_norm
                    first_actual = got_norm

            tc_item: Dict[str, Any] = {
                "index": idx,
                "name": tc["name"],
                "is_sample": tc["is_sample"],
                "passed": ok,
                "status": case_status,
                "time_ms": res.get("time_ms", 0.0),
                "stderr": (res.get("stderr") or "")[:500],
            }
            if tc["is_sample"]:
                tc_item["input"] = tc.get("input") or ""
                tc_item["expected_output"] = tc.get("expected_output") or ""
                tc_item["actual_output"] = (res.get("stdout") or "")[:500]
            else:
                tc_item["expected_preview"] = exp_norm[:120] if not ok else ""
                tc_item["actual_preview"] = got_norm[:120] if not ok else ""
            test_results.append(tc_item)

        if overall_verdict == "Accepted" and passed_cases == len(all_cases) and len(all_cases) > 0:
            score = float(prob.points)
            solved_count += 1
        elif overall_verdict == "Compilation Error" or overall_verdict == "Execution Unavailable":
            score = 0.0
        else:
            score = round((passed_cases / max(1, len(all_cases))) * float(prob.points), 1)

        total_score += score
        diagnosis = diagnose_code_error(
            lang,
            overall_verdict,
            compile_output=compile_out,
            stderr=first_stderr,
            expected_sample=first_expected,
            actual_sample=first_actual,
        )

        sub = CodeBattleSubmission(
            attempt_id=attempt.id,
            problem_id=prob.id,
            user_id=user_id,
            language=lang,
            code=code,
            verdict=overall_verdict,
            passed_cases=passed_cases,
            total_cases=len(all_cases),
            score=score,
            max_score=float(prob.points),
            time_ms=round(total_time_ms, 1),
            compile_output=compile_out[:4000],
            stderr=first_stderr[:4000],
            error_analysis=diagnosis,
            test_results_json=json.dumps(test_results, ensure_ascii=False),
        )
        db.add(sub)

    now = utc_now()
    started = _as_utc(attempt.started_at) or now
    elapsed_sec = max(1, min(attempt.time_limit_seconds, int((now - started).total_seconds())))
    attempt.submitted_at = now
    attempt.duration_seconds = elapsed_sec
    attempt.status = "EXPIRED" if timed_out else "SUBMITTED"
    attempt.total_score = round(total_score, 1)
    attempt.max_score = round(max_score, 1)
    attempt.accuracy = round((total_score / max(1.0, max_score)) * 100.0, 1)
    attempt.solved_count = solved_count
    attempt.integrity_status = _compute_integrity_status(attempt)

    db.commit()
    return get_attempt_detail(db, attempt.id, user_id)


def list_user_attempts(db: Session, user_id: int, limit: int = 30) -> List[Dict[str, Any]]:
    rows = (
        db.query(CodeBattleAttempt)
        .filter(CodeBattleAttempt.user_id == user_id)
        .order_by(CodeBattleAttempt.created_at.desc(), CodeBattleAttempt.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "title": r.title,
            "difficulty": r.difficulty,
            "num_problems": r.num_problems,
            "language": r.language,
            "generation_mode": r.generation_mode,
            "anti_copy_enabled": r.anti_copy_enabled,
            "status": r.status,
            "total_score": round(r.total_score, 1),
            "max_score": round(r.max_score, 1),
            "accuracy": round(r.accuracy, 1),
            "solved_count": r.solved_count,
            "duration_seconds": r.duration_seconds,
            "time_limit_seconds": r.time_limit_seconds,
            "integrity_status": r.integrity_status,
            "tab_switch_count": r.tab_switch_count,
            "copy_block_count": r.copy_block_count,
            "paste_block_count": r.paste_block_count,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "submitted_at": r.submitted_at.isoformat() if r.submitted_at else None,
        }
        for r in rows
    ]


def get_leaderboard(db: Session, limit: int = 20) -> List[Dict[str, Any]]:
    rows = (
        db.query(
            User.username,
            func.count(CodeBattleAttempt.id).label("battles"),
            func.sum(CodeBattleAttempt.total_score).label("total_points"),
            func.avg(CodeBattleAttempt.accuracy).label("avg_accuracy"),
            func.sum(CodeBattleAttempt.solved_count).label("total_solved"),
        )
        .join(CodeBattleAttempt, CodeBattleAttempt.user_id == User.id)
        .filter(CodeBattleAttempt.status.in_(["SUBMITTED", "EXPIRED"]))
        .group_by(User.id, User.username)
        .order_by(func.sum(CodeBattleAttempt.total_score).desc(), func.avg(CodeBattleAttempt.accuracy).desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "rank": idx + 1,
            "username": r.username,
            "battles": int(r.battles or 0),
            "total_points": round(float(r.total_points or 0.0), 1),
            "avg_accuracy": round(float(r.avg_accuracy or 0.0), 1),
            "total_solved": int(r.total_solved or 0),
        }
        for idx, r in enumerate(rows)
    ]


def analyze_submission_with_ai(
    db: Session,
    *,
    attempt_id: int,
    problem_id: int,
    user_id: int,
    preferred_provider: Optional[str] = None,
) -> Dict[str, Any]:
    """Generates a concise code review & bug-fix explanation for a submitted Code Battle problem."""
    attempt = db.query(CodeBattleAttempt).filter(CodeBattleAttempt.id == attempt_id).first()
    if not attempt:
        raise ValueError("Code Battle attempt not found.")
    if attempt.user_id != user_id and user_id != 1:
        raise PermissionError("Not authorized.")
    if attempt.status == "IN_PROGRESS":
        raise ValueError("Submit the battle first to unlock AI code analysis.")

    sub = (
        db.query(CodeBattleSubmission)
        .filter(CodeBattleSubmission.attempt_id == attempt_id, CodeBattleSubmission.problem_id == problem_id)
        .first()
    )
    prob = db.query(CodeBattleProblem).filter(CodeBattleProblem.id == problem_id).first()
    if not sub or not prob:
        raise ValueError("Submission not found.")

    mgr = AIProviderManager()
    active = mgr.get_active_provider(preferred=preferred_provider)
    if isinstance(active, OfflineMockProvider):
        return {
            "analysis": (
                f"### Code Analysis — {prob.title}\n\n"
                f"**Verdict:** {sub.verdict} ({sub.passed_cases}/{sub.total_cases} cases)\n\n"
                f"**Diagnosis:** {sub.error_analysis}\n\n"
                f"**Target Complexity:** {prob.complexity_hint or 'Optimize nested loops where possible.'}\n\n"
                f"**Editorial Hint:** {prob.editorial_hint or 'Review boundary cases and Output Format.'}"
            ),
            "model_used": "Deterministic Judge Hint",
        }

    prompt = (
        f"Problem: {prob.title} ({prob.difficulty.upper()} · {prob.topic})\n"
        f"Constraints: {prob.constraints}\n"
        f"Optimal Complexity Target: {prob.complexity_hint}\n"
        f"Student Language: {sub.language}\n"
        f"Verdict: {sub.verdict} ({sub.passed_cases}/{sub.total_cases} test cases passed)\n"
        f"Compiler Error: {sub.compile_output[:800]}\n"
        f"Runtime Stderr: {sub.stderr[:800]}\n"
        f"Student Code:\n```{sub.language}\n{sub.code[:4000]}\n```\n\n"
        "Give a crisp, helpful code analysis covering:\n"
        "1. **Root Cause / Bug Check** (exact line or logic gap if not Accepted)\n"
        "2. **Time & Space Complexity** of the student's code vs optimal target\n"
        "3. **How to Fix / Improve** (clean bullet points, short corrected snippet only if helpful)"
    )
    text, prov, model, _fb = mgr.generate_text_with_resilience(
        prompt=prompt,
        system_instruction="You are an encouraging competitive programming mentor reviewing a student's Code Battle submission.",
        temperature=0.25,
        max_tokens=1100,
        preferred=preferred_provider,
    )
    return {"analysis": text, "model_used": f"{prov} ({model})"}
