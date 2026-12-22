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
) -> tuple[str, str]:
    """
    Calls the configured AI provider respecting optional user preference with automatic fallback.
    Returns (answer_text, model_label) or raises RuntimeError if unavailable or failed.
    """
    settings.reload()
    manager = AIProviderManager()
    text, provider_name, model_name, _is_fb = manager.generate_text_with_resilience(
        prompt=prompt,
        system_instruction=system_instruction,
        media_parts=media_parts,
        preferred=preferred,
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

    # 2. Check if LLM is available via unified provider factory
    settings.reload()
    provider = get_ai_provider(preferred=preferred)
    has_llm = not isinstance(provider, OfflineMockProvider) and provider.is_available()

    # --- No material matched (greeting, syllabus overview, general concept, or image-only prompt) ---
    if not has_material:
        if not has_llm:
            offline = OfflineMockProvider()
            _, user_p = (
                _build_conversational_prompt(query, mode_instruction, syllabus_context=syllabus_context)
                if is_greeting
                else _build_general_prompt(query, mode_instruction, syllabus_context=syllabus_context)
            )
            return TutorResponse(
                answer=offline.generate_text(user_p, media_parts=media_parts),
                source_mode="general" if is_greeting else ("material" if media_parts else "no_material"),
                sources=list(attached_sources or []),
                model_used="offline",
                query=query,
                answer_mode=answer_mode,
            )

        system, user = (
            _build_conversational_prompt(query, mode_instruction, syllabus_context=syllabus_context)
            if is_greeting
            else _build_general_prompt(query, mode_instruction, syllabus_context=syllabus_context)
        )
        if media_parts:
            system += (
                "\n\nThe student attached image(s) or scanned document(s) to this message. "
                "Examine every visual detail carefully (equations, diagrams, handwriting, code, screenshots) and answer directly."
            )
        if conversation_history:
            user = f"RECENT CONVERSATION HISTORY:\n{conversation_history}\n\n{user}"
        try:
            answer_text, model_label = (
                _call_llm(user, system, media_parts=media_parts, preferred=preferred)
                if media_parts
                else _call_llm(user, system, preferred=preferred)
            )
            return TutorResponse(
                answer=clean_tutor_answer_text(answer_text),
                source_mode="general" if is_greeting else ("material" if media_parts else "no_material"),
                sources=list(attached_sources or []),
                model_used=model_label,
                retrieval_score=1.0 if media_parts else 0.0,
                query=query,
                answer_mode=answer_mode,
            )
        except RuntimeError as e:
            return TutorResponse(
                answer=f"Could not generate an answer: {e}",
                source_mode="general" if is_greeting else "no_material",
                sources=list(attached_sources or []),
                model_used="error",
                error=str(e),
                query=query,
                answer_mode=answer_mode,
            )

    # --- Material found (uploaded course docs and/or chat-attached docs) ---
    context_sections: List[str] = []
    if attached_context and attached_context.strip():
        context_sections.append(f"ATTACHED FILES IN THIS MESSAGE:\n{attached_context.strip()}")
    if relevant_chunks:
        context_sections.append(build_context_block(relevant_chunks))
    context_block = "\n\n---\n\n".join(context_sections)
    sources = list(attached_sources or []) + _build_sources(relevant_chunks, db_docs)

    if not has_llm:
        if media_parts:
            offline = OfflineMockProvider()
            return TutorResponse(
                answer=offline.generate_text(context_block + "\n\n" + query, media_parts=media_parts),
                source_mode="offline",
                sources=sources,
                model_used="offline",
                retrieval_score=top_score,
                query=query,
                answer_mode=answer_mode,
            )
        # Offline mode: return context as the "answer" with a clear disclaimer
        offline_answer = (
            "**Note: No AI service is configured. Showing retrieved study material directly.**\n\n"
            "Add `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) to your `.env` file to enable AI-generated answers.\n\n"
            "---\n\n"
        )
        if attached_context and attached_context.strip():
            offline_answer += f"**Attached Document Content:**\n{attached_context[:2500].strip()}\n\n"
        for i, chunk in enumerate(relevant_chunks, 1):
            page = chunk.get("page_number", "?")
            content = chunk.get("content", "").strip()
            offline_answer += f"**Notes Excerpt (Page {page}):**\n{content}\n\n"
        return TutorResponse(
            answer=offline_answer,
            source_mode="offline",
            sources=sources,
            model_used="offline",
            retrieval_score=top_score,
            query=query,
            answer_mode=answer_mode,
        )

    # LLM call with grounded context
    system, user = _build_grounded_prompt(
        query,
        context_block,
        mode_instruction,
        syllabus_context=syllabus_context,
    )
    if media_parts:
        system += (
            "\n\nThe student also attached image(s) or scanned document(s). "
            "Inspect all attached visuals carefully alongside the text context above."
        )
    if conversation_history:
        user = f"RECENT CONVERSATION HISTORY:\n{conversation_history}\n\n{user}"
    try:
        answer_text, model_label = (
            _call_llm(user, system, media_parts=media_parts)
            if media_parts
            else _call_llm(user, system)
        )
        return TutorResponse(
            answer=clean_tutor_answer_text(answer_text),
            source_mode="material",
            sources=sources,
            model_used=model_label,
            retrieval_score=top_score,
            query=query,
            answer_mode=answer_mode,
        )
    except RuntimeError as e:
        logger.error(f"LLM call failed for grounded answer: {e}")
        # Fallback: return context text with error message
        fallback_answer = (
            f"**AI service error:** {e}\n\n"
            "Here is the relevant material retrieved from your study documents:\n\n"
            "---\n\n"
        )
        for i, chunk in enumerate(relevant_chunks, 1):
            page = chunk.get("page_number", "?")
            content = chunk.get("content", "").strip()
            fallback_answer += f"**Notes Excerpt (Page {page}):**\n{content}\n\n"
        return TutorResponse(
            answer=fallback_answer,
            source_mode="material",
            sources=sources,
            model_used="error",
            retrieval_score=top_score,
            error=str(e),
            query=query,
            answer_mode=answer_mode,
        )


ask_tutor = get_tutor_response
