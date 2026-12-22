"""Generate university-grade practice and mock exam questions via the active LLM."""
from __future__ import annotations

import json
import random
import re
from typing import Any, Dict, List, Optional

from backend.logging_config import logger
from rag.retriever import retrieve_chunks
from services.llm_client import call_llm, llm_available

QUESTION_TYPES = ["MCQ", "MULTI_SELECT", "TRUE_FALSE", "SHORT", "LONG", "CODE"]

DEFAULT_MARKS = {
    "MCQ": 1.0,
    "MULTI_SELECT": 2.0,
    "TRUE_FALSE": 1.0,
    "SHORT": 2.0,
    "LONG": 5.0,
    "CODE": 5.0,
}

LONG_MARK_OPTIONS = {2.0, 5.0, 10.0}

# Generic placeholder phrases that must never reach a student quiz
_JUNK_PHRASES = (
    "is a core academic topic",
    "the selected subject is a core",
    "is unrelated to this subject",
    "can be ignored in examinations",
    "is only a historical footnote",
    "has no academic importance",
    "statement is taken from the study material",
)


def _contains_junk(item: Dict[str, Any]) -> bool:
    blob_parts = [
        str(item.get("question_text") or ""),
        str(item.get("correct_answer") or ""),
        str(item.get("explanation") or ""),
        " ".join(str(o) for o in (item.get("options") or [])),
    ]
    blob = " ".join(blob_parts).lower()
    return any(phrase in blob for phrase in _JUNK_PHRASES)


def _parse_json_list(raw: str) -> List[Dict[str, Any]]:
    if not raw:
        return []
    text = raw.strip()
    # Strip markdown code fences if the LLM wrapped JSON in ```json ... ```
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()

    for candidate in (text,):
        try:
            data = json.loads(candidate)
            if isinstance(data, list):
                return [x for x in data if isinstance(x, dict)]
            if isinstance(data, dict):
                for key in ("questions", "items", "quiz", "data"):
                    if isinstance(data.get(key), list):
                        return [x for x in data[key] if isinstance(x, dict)]
        except json.JSONDecodeError:
            pass

    match = re.search(r"\[[\s\S]*\]", text)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, list):
                return [x for x in data if isinstance(x, dict)]
        except json.JSONDecodeError:
            return []
    return []


def _resolve_letter_option(val: str, options: List[str]) -> Optional[str]:
    m = re.match(r"^(?:option\s*)?([a-d])(?:[.):\s]|$)", val.strip().lower())
    if m:
        idx = ord(m.group(1)) - ord("a")
        if 0 <= idx < len(options):
            return options[idx]
    return None


def _normalize_question(
    raw: Dict[str, Any],
    fallback_type: str,
    difficulty: str,
    fallback_topic: Optional[str] = None,
    chunk: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    qtype = (raw.get("question_type") or fallback_type or "MCQ").upper().replace(" ", "_")
    if qtype in {"MULTIPLE_CHOICE", "MULTIPLE-CHOICE", "MCQS"}:
        qtype = "MCQ"
    elif qtype in {"TF", "T/F", "BOOLEAN"}:
        qtype = "TRUE_FALSE"
    elif qtype in {"SHORT_ANSWER", "DESCRIPTIVE_SHORT"}:
        qtype = "SHORT"
    elif qtype in {"LONG_ANSWER", "ESSAY"}:
        qtype = "LONG"
    elif qtype in {"MULTI", "MULTIPLE_SELECT", "MSQ"}:
        qtype = "MULTI_SELECT"
    elif qtype not in QUESTION_TYPES:
        qtype = fallback_type if fallback_type in QUESTION_TYPES else "MCQ"

    text = str(raw.get("question_text") or raw.get("question") or "").strip()
    if len(text) < 12:
        return None

    raw_opts = raw.get("options")
    options: List[str] = []
    if isinstance(raw_opts, list):
        options = [str(o).strip() for o in raw_opts if str(o).strip()]
    elif isinstance(raw_opts, str):
        options = [o.strip() for o in raw_opts.split("\n") if o.strip()]

    correct_raw = raw.get("correct_answer") if raw.get("correct_answer") is not None else raw.get("answer")
    correct_str: Any = correct_raw if correct_raw is not None else ""

    if qtype == "TRUE_FALSE":
        options = ["True", "False"]
        c_low = str(correct_str).strip().lower()
        if c_low in {"true", "t", "yes", "1"}:
            correct_str = "True"
        elif c_low in {"false", "f", "no", "0"}:
            correct_str = "False"
        else:
            return None
    elif qtype == "MCQ":
        # Deduplicate while preserving order
        seen = set()
        deduped = []
        for o in options:
            key = o.lower()
            if key not in seen:
                seen.add(key)
                deduped.append(o)
        options = deduped
        if len(options) < 3:
            return None
        c_text = str(correct_str).strip()
        if not c_text:
            return None
        matched = next((o for o in options if o.lower() == c_text.lower()), None)
        if not matched:
            matched = _resolve_letter_option(c_text, options)
        if not matched:
            return None
        correct_str = matched
        if len(options) > 4:
            distractors = [o for o in options if o != matched][:3]
            options = [matched, *distractors]
        random.shuffle(options)
    elif qtype == "MULTI_SELECT":
        seen = set()
        deduped = []
        for o in options:
            key = o.lower()
            if key not in seen:
                seen.add(key)
                deduped.append(o)
        options = deduped
        if len(options) < 3:
            return None
        if isinstance(correct_str, list):
            c_items = [str(c).strip() for c in correct_str if str(c).strip()]
        else:
            c_items = [p.strip() for p in re.split(r"[;\n,]+", str(correct_str)) if p.strip()]
        resolved_items: List[str] = []
        for c_item in c_items:
            m = next((o for o in options if o.lower() == c_item.lower()), None) or _resolve_letter_option(c_item, options)
            if m and m not in resolved_items:
                resolved_items.append(m)
        if not resolved_items:
            return None
        correct_str = resolved_items
        random.shuffle(options)
    else:
        options = []
        correct_str = str(correct_str).strip()
        if not correct_str:
            return None

    try:
        marks = float(raw.get("max_marks") or DEFAULT_MARKS.get(qtype, 1.0))
    except (TypeError, ValueError):
        marks = DEFAULT_MARKS.get(qtype, 1.0)
    if qtype == "LONG" and marks not in LONG_MARK_OPTIONS:
        marks = 5.0

    item = {
        "question_type": qtype,
        "question_text": text,
        "options": options,
        "correct_answer": correct_str,
        "max_marks": marks,
        "difficulty": str(raw.get("difficulty") or difficulty).lower(),
        "topic_name": (str(raw.get("topic_name") or "").strip() or fallback_topic or None),
        "explanation": str(raw.get("explanation") or "").strip(),
        "unit_number": (chunk or {}).get("unit_number"),
        "subject_id": (chunk or {}).get("subject_id"),
        "source_excerpt": (chunk or {}).get("content", "")[:400] if chunk else raw.get("source_excerpt"),
        "page_number": (chunk or {}).get("page_number"),
        "document_id": (chunk or {}).get("document_id"),
    }
    if _contains_junk(item):
        return None
    return item


def _build_focus_label(
    topic_name: Optional[str],
    subject_name: Optional[str],
    syllabus_topics: Optional[List[str]],
) -> str:
    if topic_name and topic_name.strip():
        if subject_name:
            return f"{subject_name} — {topic_name.strip()}"
        return topic_name.strip()
    if subject_name:
        if syllabus_topics:
            sample = ", ".join(syllabus_topics[:10])
            return f"{subject_name} (covering syllabus topics such as: {sample})"
        return subject_name
    return "University Computer Science & Engineering Fundamentals (Data Structures, Algorithms, DBMS, Operating Systems, Computer Networks)"


def _llm_questions(
    *,
    context: Optional[str],
    types: List[str],
    count: int,
    difficulty: str,
    topic_name: Optional[str],
    subject_name: Optional[str],
    syllabus_topics: Optional[List[str]],
    strict_retry: bool = False,
    preferred: Optional[str] = None,
) -> List[Dict[str, Any]]:
    focus_label = _build_focus_label(topic_name, subject_name, syllabus_topics)
    max_tokens = min(6000, max(2500, count * 420))

    system = (
        "You are an experienced university professor writing authentic exam questions. "
        "Return ONLY a valid JSON array of question objects — no markdown fences, no commentary. "
        "Each object MUST contain:\n"
        '- "question_type": one of MCQ, MULTI_SELECT, TRUE_FALSE, SHORT, LONG, CODE\n'
        '- "question_text": specific, concrete, unambiguous academic question\n'
        '- "options": 4 distinct, realistic, plausible options for MCQ/MULTI_SELECT; ["True", "False"] for TRUE_FALSE; [] for SHORT/LONG/CODE\n'
        '- "correct_answer": exact matching option string for MCQ; "True" or "False" for TRUE_FALSE; JSON array of exact option strings for MULTI_SELECT; concise model answer/key points for SHORT/LONG/CODE\n'
        '- "max_marks": 1 for MCQ/TRUE_FALSE, 2 for MULTI_SELECT/SHORT, 5 or 10 for LONG, 5 for CODE\n'
        '- "difficulty": "easy", "medium", or "hard"\n'
        '- "topic_name": specific subtopic name tested by the question\n'
        '- "explanation": clear 1-3 sentence explanation of why the answer is correct\n'
        "STRICT QUALITY RULES:\n"
        "- NEVER output filler or meta-questions like 'X is a core academic topic' or 'X is unrelated to this subject'.\n"
        "- Every MCQ distractor must be technically plausible and related to the same concept.\n"
        "- Every TRUE_FALSE statement must test a real factual concept (include a balanced mix of True and False statements when multiple are asked).\n"
        "- Do NOT invent fake PDF/page citations."
    )
    if strict_retry:
        system += "\nCRITICAL: Your previous output was incomplete or invalid JSON. Output ONLY a raw JSON array starting with '[' and ending with ']'."

    if context and context.strip():
        user = (
            f"Subject/Focus: {focus_label}\n"
            f"Difficulty: {difficulty}\n"
            f"Requested types (cycle evenly): {', '.join(types)}\n"
            f"Exact number of questions required: {count}\n"
            f"Base questions faithfully on the uploaded study material below. "
            f"If the material only covers part of the topic, test real academic depth from that material.\n\n"
            f"STUDY MATERIAL:\n{context[:6500]}"
        )
    else:
        user = (
            f"Subject/Focus: {focus_label}\n"
            f"Difficulty: {difficulty}\n"
            f"Requested types (cycle evenly): {', '.join(types)}\n"
            f"Exact number of questions required: {count}\n"
            f"No uploaded notes were provided for this topic — generate rigorous, real university exam questions "
            f"from established textbook knowledge covering diverse subtopics."
        )

    text, _model = call_llm(
        user,
        system,
        preferred=preferred,
        allow_offline=False,
        max_tokens=max_tokens,
        temperature=0.45 if not strict_retry else 0.25,
    )
    parsed = _parse_json_list(text)
    fallback_topic = (topic_name or subject_name or "General CS").strip()
    results: List[Dict[str, Any]] = []
    seen_texts = set()
    for i, item in enumerate(parsed):
        q = _normalize_question(item, types[i % len(types)], difficulty, fallback_topic=fallback_topic)
        if q:
            norm_q = re.sub(r"\s+", " ", q["question_text"].lower())
            if norm_q not in seen_texts:
                seen_texts.add(norm_q)
                results.append(q)
    return results


def generate_questions(
    *,
    count: int = 5,
    question_types: Optional[List[str]] = None,
    difficulty: str = "medium",
    subject_id: Optional[int] = None,
    subject_name: Optional[str] = None,
    syllabus_topics: Optional[List[str]] = None,
    unit_number: Optional[int] = None,
    topic_name: Optional[str] = None,
    long_marks: float = 5.0,
    preferred: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Returns {questions, grounded, sources}.
    Always uses the active online LLM (OpenAI when preferred, Gemini otherwise),
    grounded on RAG chunks when available or rigorous subject knowledge when not.
    Raises RuntimeError clearly if no online AI provider is configured or generation fails.
    """
    types = [t.upper().replace(" ", "_") for t in (question_types or ["MCQ", "TRUE_FALSE", "SHORT"])]
    types = [t for t in types if t in QUESTION_TYPES] or ["MCQ", "SHORT"]
    count = max(1, min(int(count), 20))
    difficulty = (difficulty or "medium").lower()

    if not llm_available():
        raise RuntimeError(
            "No online AI provider is configured to generate quiz questions. "
            "Add OPENAI_API_KEY (or GEMINI_API_KEY) to your .env file and restart the server."
        )

    query_parts = [p for p in (topic_name, subject_name) if p and p.strip()]
    query = " ".join(query_parts) if query_parts else "important definitions concepts and exam topics"
    retrieval = retrieve_chunks(query=query, subject_id=subject_id, unit_number=unit_number)
    chunks = retrieval.chunks or []
    grounded = bool(chunks)

    context_block: Optional[str] = None
    if grounded:
        from rag.retriever import build_context_block
        context_block = build_context_block(chunks)

    questions: List[Dict[str, Any]] = []
    last_exc: Optional[Exception] = None

    for attempt in range(2):
        needed = count - len(questions)
        if needed <= 0:
            break
        try:
            batch = _llm_questions(
                context=context_block,
                types=types,
                count=count if attempt == 0 else needed,
                difficulty=difficulty,
                topic_name=topic_name,
                subject_name=subject_name,
                syllabus_topics=syllabus_topics,
                strict_retry=(attempt > 0),
                preferred=preferred,
            )
            existing_texts = {re.sub(r"\s+", " ", q["question_text"].lower()) for q in questions}
            for q in batch:
                key = re.sub(r"\s+", " ", q["question_text"].lower())
                if key not in existing_texts:
                    existing_texts.add(key)
                    questions.append(q)
        except Exception as exc:
            last_exc = exc
            logger.warning(f"LLM question generation attempt {attempt + 1} failed: {type(exc).__name__}: {exc}")

    if not questions:
        detail = f" ({last_exc})" if last_exc else ""
        raise RuntimeError(
            f"AI question generation failed. Verify your OpenAI or Gemini API key and try again.{detail}"
        )

    questions = questions[:count]
    for q in questions:
        if q["question_type"] == "LONG":
            q["max_marks"] = float(long_marks if long_marks in LONG_MARK_OPTIONS else 5.0)
        if topic_name and topic_name.strip() and not q.get("topic_name"):
            q["topic_name"] = topic_name.strip()
        if subject_id and not q.get("subject_id"):
            q["subject_id"] = subject_id

    sources = [
        {
            "document_id": c.get("document_id"),
            "filename": c.get("filename"),
            "page_number": c.get("page_number"),
            "excerpt": (c.get("content") or "")[:200],
        }
        for c in chunks[:5]
    ]
    return {"questions": questions, "grounded": grounded, "sources": sources}
