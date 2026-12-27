"""
services/tutor_service.py — AI Tutor answer generation service.

Orchestrates:
  1. RAG retrieval (rag/retriever.py)
  2. Prompt construction (with or without retrieved context)
  3. LLM call (Gemini → OpenAI → offline fallback)
  4. TutorResponse assembly with honest source attribution
"""
from dataclasses import dataclass, field
import re
from typing import List, Dict, Any, Optional

from backend.config import settings
from backend.logging_config import logger
from rag.retriever import retrieve_chunks, build_context_block, RetrievalResult
from tools.web_research import perform_live_web_research


# ---------------------------------------------------------------------------
# Answer mode definitions
# ---------------------------------------------------------------------------

ANSWER_MODES: Dict[str, str] = {
    "Simple explanation": (
        "Give a clear, concise explanation in simple language. "
        "Avoid jargon. Aim for 3–5 sentences."
    ),
    "Detailed explanation": (
        "Give a thorough, multi-paragraph explanation covering all key concepts. "
        "Use structured prose with logical flow."
    ),
    "Exam answer": (
        "Write a formal, academic-style answer suitable for a university exam. "
        "Use correct terminology, structured paragraphs, and conclude clearly."
    ),
    "2-mark answer": (
        "Write a precise 2-mark exam answer. "
        "Keep it to 2–3 sentences covering only the core definition or fact."
    ),
    "5-mark answer": (
        "Write a 5-mark exam answer. "
        "Cover the main concept, key points, and a brief example. ~150 words."
    ),
    "10-mark answer": (
        "Write a comprehensive 10-mark exam answer. "
        "Include introduction, detailed explanation with sub-points, examples, "
        "and a conclusion. ~300–400 words."
    ),
    "With examples": (
        "Explain the concept clearly and include at least one concrete, "
        "worked example to illustrate the idea."
    ),
}

DEFAULT_ANSWER_MODE = "Simple explanation"

_GREETING_RE = re.compile(
    r"^\s*(hi+|hello+|hey+|hlo+|yo|hola|namaste|good\s+(morning|afternoon|evening|night)|"
    r"how\s+are\s+you(\s+doing)?|who\s+are\s+you|what\s+can\s+you\s+do|help|thanks?|thank\s+you|ok|okay)\b[!.?,\s]*$",
    re.IGNORECASE,
)

_RELEVANCE_STOPWORDS = {
    "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
    "explain", "define", "describe", "tell", "give", "show", "write", "about",
    "briefly", "simply", "detail", "details", "example", "examples", "please",
    "could", "would", "should", "with", "from", "into", "this", "that", "these",
    "those", "there", "their", "have", "been", "does", "doing", "using", "used",
    "make", "concept", "topic", "subject", "notes", "question", "answer", "mark",
    "marks", "sentences", "sentence", "words",
}


def is_conversational_message(query: str) -> bool:
    """Returns True for greetings, thanks, and short meta-conversational prompts."""
    clean = (query or "").strip()
    if not clean:
        return True
    if _GREETING_RE.match(clean):
        return True
    words = re.findall(r"[a-zA-Z0-9]+", clean.lower())
    greet_tokens = {"hi", "hello", "hey", "hlo", "bro", "sir", "buddy", "copilot", "tutor", "ai", "thanks", "thank", "you", "ok", "okay"}
    if 1 <= len(words) <= 3 and all(w in greet_tokens for w in words):
        return True
    return False


def filter_relevant_chunks(
    query: str,
    chunks: List[Dict[str, Any]],
    strong_dense_threshold: float = 0.58,
    hybrid_min_score: float = 0.22,
) -> List[Dict[str, Any]]:
    """
    Filters retrieved RAG chunks so irrelevant study documents are not attached to
    greetings, general-knowledge questions, or off-topic queries.
    """
    if not chunks or is_conversational_message(query):
        return []

    raw_tokens = re.findall(r"[a-z0-9_+#.-]+", (query or "").lower())
    distinct_tokens = [
        t for t in raw_tokens
        if len(t) >= 3 and t not in _RELEVANCE_STOPWORDS
    ]

    kept: List[Dict[str, Any]] = []
    for ch in chunks:
        score = float(ch.get("score", 0.0) or 0.0)
        if score >= strong_dense_threshold:
            kept.append(ch)
            continue

        if score < hybrid_min_score and len(distinct_tokens) > 0:
            continue

        haystack = " ".join(
            str(x)
            for x in (
                ch.get("content") or "",
                ch.get("topic_name") or "",
                ch.get("document_name") or ch.get("filename") or "",
            )
            if x
        ).lower()

        if distinct_tokens and any(tok in haystack for tok in distinct_tokens):
            kept.append(ch)

    return kept


_EXPLICIT_WEB_RE = re.compile(
    r"\b(latest|recent|recently|current|currently|today|2024|2025|2026|2027|"
    r"new\s+version|release\s+notes|changelog|trending|news|update|updates|"
    r"state\s+of\s+the\s+art|sota|benchmark|benchmarks|roadmap|deprecated|"
    r"search\s+(?:the\s+)?(?:web|online|internet)|web\s+search|look\s+up|"
    r"from\s+the\s+internet|official\s+docs|official\s+documentation|"
    r"research\s+papers?|cite\s+sources|sources?\s+online)\b",
    re.I,
)
_WORKSPACE_ONLY_RE = re.compile(
    r"\b(my\s+(?:subjects?|syllabus|courses?|topics?|schedule|timetable|calendar|exams?|tasks?|reminders?|goals?|weaknesses?|notes?)|"
    r"attached\s+(?:file|files|image|images|pdf|document|screenshot)|"
    r"uploaded\s+(?:notes?|pdf|document|file)|this\s+(?:image|pdf|document|screenshot|file))\b",
    re.I,
)


def should_use_web_research(
    query: str,
    relevant_chunks: Optional[List[Dict[str, Any]]] = None,
    has_attachments: bool = False,
    syllabus_context: Optional[str] = None,
) -> bool:
    """Determines automatically when the AI Tutor should search live web sources.

    Triggers when the question needs current information, external research,
    or knowledge beyond uploaded course material, while skipping greetings and
    pure local attachment/workspace-only questions.
    """
    clean = (query or "").strip()
    if not clean or is_conversational_message(clean):
        return False

    explicit_web = bool(_EXPLICIT_WEB_RE.search(clean))
    if explicit_web:
        return True

    if _WORKSPACE_ONLY_RE.search(clean):
        return False

    if has_attachments and len(clean.split()) <= 16:
        return False

    chunks = relevant_chunks or []
    if not chunks:
        return True

    top_score = max(float(ch.get("score", 0.0) or 0.0) for ch in chunks)
    # If local notes only weakly match and the prompt asks a conceptual/comparative research question,
    # enrich with external sources as well.
    return top_score < 0.58


def merge_citation_sources(
    base_sources: Optional[List[Dict[str, Any]]],
    extra_sources: Optional[List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """Merges document and web citation items without duplicating identical URLs or chunks."""
    merged: List[Dict[str, Any]] = []
    seen_keys = set()

    for src in list(base_sources or []) + list(extra_sources or []):
        if not isinstance(src, dict):
            continue
        url = (src.get("url") or "").strip()
        if url:
            key = ("web", url)
        else:
            key = ("doc", src.get("document_id"), src.get("document_name") or src.get("filename"), src.get("chunk_index"))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        merged.append(src)
    return merged


# ---------------------------------------------------------------------------
# Response dataclass
# ---------------------------------------------------------------------------

@dataclass
class TutorResponse:
    """
    Structured answer from the AI Tutor.

    source_mode values:
      "material"    — answer grounded in uploaded study material
      "general"     — no matching material; answer from model's general knowledge
      "no_material" — vector store empty / no material uploaded at all
      "offline"     — no LLM key configured; context shown as-is
    """
    answer: str = ""
    source_mode: str = "general"   # "material" | "general" | "no_material" | "offline"
    sources: List[Dict[str, Any]] = field(default_factory=list)
    model_used: str = "none"
    retrieval_score: float = 0.0
    answer_mode: str = DEFAULT_ANSWER_MODE
    query: str = ""
    web_search_used: bool = False
    error: Optional[str] = None


from models.ai_provider import AIProviderManager, get_ai_provider, GeminiProvider, OpenAIProvider, OfflineMockProvider
from services.llm_client import llm_available


# ---------------------------------------------------------------------------
# LLM client helpers
# ---------------------------------------------------------------------------

def _call_gemini(prompt: str, system_instruction: str) -> str:
    """Calls Gemini via google-genai SDK through GeminiProvider."""
    gemini = GeminiProvider()
    return gemini.generate_text(prompt, system_instruction=system_instruction)


def _call_openai(prompt: str, system_instruction: str) -> str:
    """Calls OpenAI chat completions API through OpenAIProvider."""
    openai_p = OpenAIProvider()
    return openai_p.generate_text(prompt, system_instruction=system_instruction)


def _call_llm(
    prompt: str,
    system_instruction: str,
    media_parts: Optional[List[Dict[str, Any]]] = None,
    preferred: Optional[str] = None,
    enable_web_search: bool = False,
    web_sources_out: Optional[List[Dict[str, Any]]] = None,
) -> tuple[str, str]:
    """
    Calls the configured AI provider respecting optional user preference with automatic fallback.
    Returns (answer_text, model_label) or raises RuntimeError if unavailable or failed.
    """
    settings.reload()
    manager = AIProviderManager()
    extra: Dict[str, Any] = {}
    if media_parts:
        extra["media_parts"] = media_parts
    if preferred is not None:
        extra["preferred"] = preferred
    if enable_web_search:
        extra["enable_web_search"] = True
        if web_sources_out is not None:
            extra["web_sources_out"] = web_sources_out

    text, provider_name, model_name, _is_fb = manager.generate_text_with_resilience(
        prompt=prompt,
        system_instruction=system_instruction,
        **extra,
    )
    if provider_name == "Offline":
        raise RuntimeError("No AI service is configured.")
    return text, f"{provider_name} ({model_name})"


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

_BASE_SYSTEM = (
    "You are an AI Academic Tutor helping a university student understand their course material. "
    "Be accurate, educational, and honest. "
    "Never fabricate information. "
    "Use clean Markdown formatting: use headings with a space (e.g. '### Topic'), never wrap headings in bold (**), "
    "and write simple math/arrows with clean Unicode symbols (e.g. A → B, X → Y, ≤, ≥, ≠) or valid LaTeX ($...$ / $$...$$) for complex equations. "
    "Write smooth textbook-style prose WITHOUT inserting inline source labels such as (Source 1), (Source 2), [Source 1], or document/chunk IDs."
)

_INLINE_SOURCE_TAG_RE = re.compile(
    r"\s*(?:\(\s*Sources?\s+\d+(?:\s*[,;&-]\s*(?:Sources?\s+)?\d+)*\s*\)|\[\s*Sources?\s+\d+(?:\s*[,;&-]\s*(?:Sources?\s+)?\d+)*\s*\])",
    re.IGNORECASE,
)
_BOLD_HEADING_RE = re.compile(r"^(\s*)\*\*\s*(#{1,6})\s*([^\n*]+?)\s*\*\*\s*$", re.MULTILINE)
_TIGHT_HEADING_RE = re.compile(r"^(\s*)(#{2,6})([^\s#\n])", re.MULTILINE)


def clean_tutor_answer_text(text: str) -> str:
    """Removes inline (Source N) / [Source N] clutter and normalizes malformed headings outside code blocks."""
    if not text:
        return text
    # Split by fenced code blocks so code comments (# ...) and code literals are never altered
    parts = re.split(r"(```[\s\S]*?```)", text)
    cleaned_parts: List[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            cleaned_parts.append(part)
            continue
        # Further protect inline `code` spans from citation stripping
        subparts = re.split(r"(`[^`\n]+`)", part)
        for s_idx, sub in enumerate(subparts):
            if s_idx % 2 == 1:
                continue
            sub = _INLINE_SOURCE_TAG_RE.sub("", sub)
            sub = _BOLD_HEADING_RE.sub(r"\1\2 \3", sub)
            sub = _TIGHT_HEADING_RE.sub(r"\1\2 \3", sub)
            # Clean any space left right before punctuation after stripping (Source N)
            sub = re.sub(r"[ \t]+([.,;:!?])", r"\1", sub)
            # Collapse duplicate horizontal spaces on non-indented text
            sub = re.sub(r"(?<!^)(?<!\n)[ \t]{2,}", " ", sub)
            subparts[s_idx] = sub
        cleaned_parts.append("".join(subparts))
    return "".join(cleaned_parts).strip()

def _build_grounded_prompt(
    query: str,
    context_block: str,
    mode_instruction: str,
    syllabus_context: Optional[str] = None,
) -> tuple[str, str]:
    """Builds a material-grounded prompt pair (system, user)."""
    system = (
        f"{_BASE_SYSTEM}\n\n"
        f"Answer style: {mode_instruction}\n\n"
        "IMPORTANT RULES:\n"
        "1. Think carefully about what the student is asking: syllabus guidance, document details, or general concepts.\n"
        "2. Base your answer primarily on the STUDY MATERIAL provided below whenever it is relevant.\n"
        "3. If the retrieved snippets only partially cover the question or belong to a different topic, state that clearly and provide an accurate general academic explanation instead of refusing.\n"
        "4. Do NOT fabricate facts, page numbers, or filenames not present in the context.\n"
        "5. Do NOT include inline tags like (Source 1), (Source 2), [Source 1], or a Sources list at the bottom of your answer — the UI tracks references separately.\n"
        "6. Structure your answer clearly with readable headings (always put a space after ###) and crisp bullet points or tables where helpful."
    )
    syllabus_part = (
        f"STUDENT COURSES & SYLLABUS CONTEXT:\n{syllabus_context}\n\n"
        if syllabus_context
        else ""
    )
    user = (
        f"{syllabus_part}"
        f"STUDY MATERIAL (retrieved from student's uploaded documents):\n"
        f"{'='*60}\n"
        f"{context_block}\n"
        f"{'='*60}\n\n"
        f"STUDENT QUESTION: {query}\n\n"
        f"Think through the student's question carefully and answer clearly."
    )
    return system, user


def _build_general_prompt(
    query: str,
    mode_instruction: str,
    syllabus_context: Optional[str] = None,
) -> tuple[str, str]:
    """Builds a general-knowledge / syllabus-aware prompt (no matching uploaded chunk)."""
    system = (
        f"{_BASE_SYSTEM}\n\n"
        f"Answer style: {mode_instruction}\n\n"
        "IMPORTANT RULES:\n"
        "1. Think carefully about the student's question.\n"
        "2. If they are asking about their courses, units, or syllabus, use the STUDENT COURSES & SYLLABUS CONTEXT below accurately.\n"
        "3. Otherwise, answer directly and helpfully from your general academic knowledge.\n"
        "4. Do not invent uploaded document filenames or page numbers."
    )
    syllabus_part = (
        f"STUDENT COURSES & SYLLABUS CONTEXT:\n{syllabus_context}\n\n"
        if syllabus_context
        else ""
    )
    user = f"{syllabus_part}STUDENT QUESTION: {query}"
    return system, user


def _build_web_research_prompt(
    query: str,
    web_context_block: str,
    mode_instruction: str,
    rag_context_block: Optional[str] = None,
    syllabus_context: Optional[str] = None,
) -> tuple[str, str]:
    """Builds a multi-source real-time web research synthesis prompt preserving clickable URLs."""
    system = (
        f"{_BASE_SYSTEM}\n\n"
        f"Answer style: {mode_instruction}\n\n"
        "REAL-TIME WEB RESEARCH & SYNTHESIS RULES:\n"
        "1. First check whether each retrieved WEB RESEARCH SOURCE is actually relevant to the student's exact question.\n"
        "2. If a retrieved source is off-topic or discusses a different concept (e.g., an unrelated Wikipedia article), IGNORE it completely — do NOT summarize it, do NOT cite it, and do NOT say 'the provided materials do not state...'. Answer directly and accurately from your own knowledge.\n"
        "3. When retrieved sources ARE directly relevant, synthesize a clear, accurate answer and include clickable Markdown links to those URLs, e.g. [Python Docs](https://docs.python.org/...).\n"
        "4. Never fabricate URLs, statistics, or citations not present in retrieved sources or verified search results.\n"
        "5. Do NOT use placeholder labels like (Source 1) or [Source 2]; keep structured Markdown headings (space after ###)."
    )
    sections: List[str] = []
    if syllabus_context:
        sections.append(f"STUDENT COURSES & SYLLABUS CONTEXT:\n{syllabus_context}")
    if rag_context_block and rag_context_block.strip():
        sections.append(f"COURSE STUDY MATERIAL & ATTACHMENTS:\n{'='*60}\n{rag_context_block.strip()}\n{'='*60}")
    if web_context_block and web_context_block.strip():
        sections.append(f"WEB RESEARCH SOURCES (retrieved live across multiple websites):\n{'='*60}\n{web_context_block.strip()}\n{'='*60}")
    sections.append(
        f"STUDENT QUESTION: {query}\n\n"
        "Answer the student's question accurately and directly. Only cite web pages that are directly relevant to the question — silently ignore any unrelated web pages."
    )
    return system, "\n\n".join(sections)


def _build_conversational_prompt(
    query: str,
    mode_instruction: str,
    syllabus_context: Optional[str] = None,
) -> tuple[str, str]:
    """Builds a warm, intelligent conversational prompt for greetings and check-ins."""
    system = (
        "You are an intelligent, encouraging AI Academic Tutor in the Student Copilot workspace.\n"
        "When the student greets you (like 'Hi' or 'Hello') or sends casual chat, respond warmly and concisely, "
        "optionally offering concrete help with their registered courses or syllabus topics shown below without dumping raw study notes."
    )
    syllabus_part = (
        f"STUDENT WORKSPACE CONTEXT:\n{syllabus_context}\n\n"
        if syllabus_context
        else ""
    )
    user = f"{syllabus_part}STUDENT MESSAGE: {query}"
    return system, user


# ---------------------------------------------------------------------------
# Citation builder
# ---------------------------------------------------------------------------

def _build_sources(chunks: List[Dict[str, Any]], db_docs: Optional[Dict[int, Any]] = None) -> List[Dict[str, Any]]:
    """
    Converts raw vector-store chunk dicts into clean citation dicts.
    db_docs: optional mapping of document_id -> Document ORM object for filename lookup.
    """
    sources = []
    seen_ids = set()
    for chunk in chunks:
        doc_id = chunk.get("document_id")
        chunk_idx = chunk.get("chunk_index", 0)
        uid = (doc_id, chunk_idx)
        if uid in seen_ids:
            continue
        seen_ids.add(uid)

        filename = chunk.get("filename") or chunk.get("document_name") or "Study Material"
        if db_docs and doc_id in db_docs:
            filename = db_docs[doc_id].filename

        sources.append({
            "document_id": doc_id,
            "document_name": filename,
            "filename": filename,
            "page_number": chunk.get("page_number", "?"),
            "subject_id": chunk.get("subject_id"),
            "unit_number": chunk.get("unit_number"),
            "topic_name": chunk.get("topic_name") or "General",
            "excerpt": chunk.get("content", "")[:300].strip(),
            "score": chunk.get("score", 0.0),
            "chunk_index": chunk_idx,
        })
    return sources


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_tutor_response(
    query: str,
    subject_id: Optional[int] = None,
    unit_number: Optional[int] = None,
    answer_mode: str = DEFAULT_ANSWER_MODE,
    top_k: int = settings.RAG_TOP_K,
    db_docs: Optional[Dict[int, Any]] = None,
    user_id: Optional[int] = None,
    conversation_history: Optional[str] = None,
    db: Optional[Any] = None,
    syllabus_context: Optional[str] = None,
    attached_context: Optional[str] = None,
    attached_sources: Optional[List[Dict[str, Any]]] = None,
    media_parts: Optional[List[Dict[str, Any]]] = None,
    preferred: Optional[str] = None,
) -> TutorResponse:
    """
    Main entry point: retrieves relevant chunks then calls the LLM to generate an answer.
    Supports optional chat attachments (extracted document context + multimodal images/PDFs).
    """
    has_attachments = bool((attached_context and attached_context.strip()) or media_parts)
    if (not query or not query.strip()) and not has_attachments:
        return TutorResponse(
            answer="Please enter a question.",
            source_mode="general",
            query=query,
        )
    if (not query or not query.strip()) and has_attachments:
        query = (
            "Analyze the attached file(s) and image(s), explain clearly what they contain, "
            "and solve or answer any questions shown."
        )

    mode_instruction = ANSWER_MODES.get(answer_mode, ANSWER_MODES[DEFAULT_ANSWER_MODE])

    # Reload environment to catch any recent changes to .env or environment variables
    settings.reload()

    is_greeting = is_conversational_message(query) and not has_attachments

    # 1. Retrieve relevant chunks (skip RAG for conversational greetings)
    if is_greeting:
        relevant_chunks: List[Dict[str, Any]] = []
    else:
        retrieval: RetrievalResult = retrieve_chunks(
            query=query,
            top_k=top_k,
            subject_id=subject_id,
            unit_number=unit_number,
            user_id=user_id,
            db=db,
        )
        relevant_chunks = filter_relevant_chunks(query, retrieval.chunks)

    has_material = len(relevant_chunks) > 0 or bool(attached_context and attached_context.strip())
    top_score = 1.0 if (attached_context and attached_context.strip()) else (relevant_chunks[0].get("score", 0.0) if relevant_chunks else 0.0)

    # 1B. Automatic Real-Time Web Research when current/external/multi-source knowledge is needed
    needs_web = (
        not is_greeting
        and should_use_web_research(
            query,
            relevant_chunks=relevant_chunks,
            has_attachments=has_attachments,
            syllabus_context=syllabus_context,
        )
    )
    web_res: Dict[str, Any] = {"sources": [], "context_block": ""}
    if needs_web:
        try:
            web_res = perform_live_web_research(query, max_results=4, fetch_pages=True)
        except Exception as exc:
            logger.warning(f"Live web research fallback skipped cleanly: {exc}")
            web_res = {"sources": [], "context_block": ""}

    web_sources: List[Dict[str, Any]] = list(web_res.get("sources") or [])
    web_context_block: str = (web_res.get("context_block") or "").strip()

    rag_sections: List[str] = []
    if attached_context and attached_context.strip():
        rag_sections.append(f"ATTACHED FILES IN THIS MESSAGE:\n{attached_context.strip()}")
    if relevant_chunks:
        rag_sections.append(build_context_block(relevant_chunks))
    rag_context_block = "\n\n---\n\n".join(rag_sections)

    local_sources = list(attached_sources or []) + (_build_sources(relevant_chunks, db_docs) if relevant_chunks else [])
    combined_sources = merge_citation_sources(local_sources, web_sources)

    # 2. Check if LLM is available via unified provider factory
    settings.reload()
    provider = get_ai_provider(preferred=preferred)
    has_llm = not isinstance(provider, OfflineMockProvider) and provider.is_available()

    if not has_llm:
        offline = OfflineMockProvider()
        if web_context_block:
            _, offline_web_prompt = _build_web_research_prompt(
                query,
                web_context_block,
                mode_instruction,
                rag_context_block=rag_context_block,
                syllabus_context=syllabus_context,
            )
            return TutorResponse(
                answer=offline.generate_text(offline_web_prompt, media_parts=media_parts),
                source_mode="material" if has_material else "no_material",
                sources=combined_sources,
                model_used="offline+web" if web_sources else "offline",
                retrieval_score=top_score,
                query=query,
                answer_mode=answer_mode,
                web_search_used=bool(web_sources),
            )
        if not has_material:
            _, user_p = (
                _build_conversational_prompt(query, mode_instruction, syllabus_context=syllabus_context)
                if is_greeting
                else _build_general_prompt(query, mode_instruction, syllabus_context=syllabus_context)
            )
            return TutorResponse(
                answer=offline.generate_text(user_p, media_parts=media_parts),
                source_mode="general" if is_greeting else ("material" if media_parts else "no_material"),
                sources=combined_sources,
                model_used="offline",
                query=query,
                answer_mode=answer_mode,
            )
        if media_parts:
            return TutorResponse(
                answer=offline.generate_text(rag_context_block + "\n\n" + query, media_parts=media_parts),
                source_mode="offline",
                sources=combined_sources,
                model_used="offline",
                retrieval_score=top_score,
                query=query,
                answer_mode=answer_mode,
            )
        offline_answer = (
            "**Note: No AI service is configured. Showing retrieved study material directly.**\n\n"
            "Add `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) to your `.env` file to enable AI-generated answers.\n\n"
            "---\n\n"
        )
        if attached_context and attached_context.strip():
            offline_answer += f"**Attached Document Content:**\n{attached_context[:2500].strip()}\n\n"
        for chunk in relevant_chunks:
            page = chunk.get("page_number", "?")
            content = chunk.get("content", "").strip()
            offline_answer += f"**Notes Excerpt (Page {page}):**\n{content}\n\n"
        return TutorResponse(
            answer=offline_answer,
            source_mode="offline",
            sources=combined_sources,
            model_used="offline",
            retrieval_score=top_score,
            query=query,
            answer_mode=answer_mode,
        )

    # 3. Assemble prompt & invoke LLM (with native Gemini Search Grounding when needs_web=True)
    if is_greeting:
        system, user = _build_conversational_prompt(query, mode_instruction, syllabus_context=syllabus_context)
    elif needs_web:
        system, user = _build_web_research_prompt(
            query,
            web_context_block,
            mode_instruction,
            rag_context_block=rag_context_block,
            syllabus_context=syllabus_context,
        )
    elif has_material:
        system, user = _build_grounded_prompt(
            query,
            rag_context_block,
            mode_instruction,
            syllabus_context=syllabus_context,
        )
    else:
        system, user = _build_general_prompt(
            query,
            mode_instruction,
            syllabus_context=syllabus_context,
        )

    if media_parts:
        system += (
            "\n\nThe student attached image(s) or scanned document(s) to this message. "
            "Examine every visual detail carefully alongside any text or web context and answer directly."
        )
    if conversation_history:
        user = f"RECENT CONVERSATION HISTORY:\n{conversation_history}\n\n{user}"

    gemini_web_sources: List[Dict[str, Any]] = []
    try:
        answer_text, model_label = _call_llm(
            user,
            system,
            media_parts=media_parts,
            preferred=preferred,
            enable_web_search=needs_web,
            web_sources_out=gemini_web_sources if needs_web else None,
        )
        final_sources = merge_citation_sources(combined_sources, gemini_web_sources)
        return TutorResponse(
            answer=clean_tutor_answer_text(answer_text),
            source_mode="general" if is_greeting else ("material" if (has_material or media_parts) else "no_material"),
            sources=final_sources,
            model_used=model_label,
            retrieval_score=1.0 if media_parts else top_score,
            query=query,
            answer_mode=answer_mode,
            web_search_used=bool(needs_web or web_sources or gemini_web_sources),
        )
    except RuntimeError as e:
        logger.error(f"LLM call failed for tutor answer: {e}")
        if web_sources or has_material:
            parts = [f"**AI service note:** {e}\n"]
            if web_sources:
                parts.append("Here is the verified information retrieved from multiple web sources:\n")
                for idx_w, ws in enumerate(web_sources[:4], start=1):
                    parts.append(
                        f"**{idx_w}. [{ws['title']}]({ws['url']})** ({ws['domain']})\n"
                        f"{(ws.get('content') or ws.get('excerpt') or '')[:420]}\n"
                    )
            for chunk in relevant_chunks:
                page = chunk.get("page_number", "?")
                content = chunk.get("content", "").strip()
                parts.append(f"**Notes Excerpt (Page {page}):**\n{content}\n")
            return TutorResponse(
                answer="\n".join(parts),
                source_mode="material" if has_material else "no_material",
                sources=combined_sources,
                model_used="error",
                retrieval_score=top_score,
                error=str(e),
                query=query,
                answer_mode=answer_mode,
                web_search_used=bool(web_sources),
            )
        return TutorResponse(
            answer=f"Could not generate an answer: {e}",
            source_mode="general" if is_greeting else "no_material",
            sources=combined_sources,
            model_used="error",
            error=str(e),
            query=query,
            answer_mode=answer_mode,
        )


ask_tutor = get_tutor_response
