"""
rag/retriever.py — RAG retrieval layer for the AI Tutor.

Wraps the LocalVectorStore search behind a clean, testable interface.
Handles query embedding, subject/unit filtering, and context-char capping.
"""
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

from backend.config import settings
from backend.logging_config import logger
from rag.embeddings import (
    GeminiEmbeddingGenerator,
    LocalSemanticEmbeddingGenerator,
    get_embedding_generator,
)
from rag.vector_store import get_vector_store


@dataclass
class RetrievalResult:
    """
    Output of a single retrieval call.

    Attributes:
        chunks: Ranked list of matching vector-store metadata dicts (with 'score').
        query_embedding: The raw query embedding vector used for search.
        total_chars: Total character count across all returned chunks.
        truncated: True if some chunks were dropped due to max_context_chars.
        subject_id: Filter used (or None).
        unit_number: Filter used (or None).
        user_id: User scoping filter used (or None).
    """
    chunks: List[Dict[str, Any]] = field(default_factory=list)
    query_embedding: List[float] = field(default_factory=list)
    total_chars: int = 0
    truncated: bool = False
    subject_id: Optional[int] = None
    unit_number: Optional[int] = None
    user_id: Optional[int] = None


def retrieve_chunks(
    query: str,
    top_k: int = settings.RAG_TOP_K,
    subject_id: Optional[int] = None,
    unit_number: Optional[int] = None,
    user_id: Optional[int] = None,
    max_context_chars: int = settings.MAX_CONTEXT_CHARS,
    db=None,
) -> RetrievalResult:
    """
    Retrieve the most relevant chunks for a natural-language query.

    Steps:
    1. Hydrate vector store from SQL DB if empty and db session is provided.
    2. Embed the query using the configured embedding generator.
    3. Search the vector store (hybrid dense cosine + BM25 lexical) with optional filters.
    4. Trim results to stay within max_context_chars.
    5. Return a RetrievalResult with ranked chunks and metadata.
    """
    if not query or not query.strip():
        logger.warning("retrieve_chunks called with empty query.")
        return RetrievalResult(subject_id=subject_id, unit_number=unit_number, user_id=user_id)

    v_store = get_vector_store()
    if db is not None and v_store.count() == 0:
        v_store.hydrate_from_db(db)

    if v_store.count() == 0:
        logger.debug("Vector store is empty; skipping query embedding API call.")
        return RetrievalResult(subject_id=subject_id, unit_number=unit_number, user_id=user_id)

    # Pre-check matching candidate chunks so we skip remote embedding API calls
    # when no chunks match filters OR when all stored chunks use 1024-dim local hashes.
    metas = getattr(v_store, "metadata", None)
    candidate_metas: Optional[List[Dict[str, Any]]] = None
    if isinstance(metas, list) and len(metas) == v_store.count():
        candidate_metas = []
        for meta in metas:
            if subject_id is not None and meta.get("subject_id") != subject_id:
                continue
            if unit_number is not None and meta.get("unit_number") != unit_number:
                continue
            if user_id is not None:
                chunk_user = meta.get("user_id")
                if chunk_user is not None and chunk_user != user_id:
                    continue
                elif chunk_user is None and user_id != 1:
                    continue
            candidate_metas.append(meta)

        if not candidate_metas:
            logger.debug("No candidate chunks match filters; skipping query embedding API call.")
            return RetrievalResult(subject_id=subject_id, unit_number=unit_number, user_id=user_id)

    # 1. Embed query (align dimension when indexed chunks are local 1024-dim vectors)
    embedder = get_embedding_generator()
    if (
        isinstance(embedder, GeminiEmbeddingGenerator)
        and candidate_metas is not None
        and all(m.get("embedding_dim") == 1024 for m in candidate_metas)
    ):
        logger.debug("Using local 1024-dim embedder to match indexed chunks cleanly without API roundtrip.")
        embedder = LocalSemanticEmbeddingGenerator()

    query_embedding = embedder.embed_text(query.strip())
    logger.debug(f"Query embedded: dim={len(query_embedding)}, query='{query[:60]}...'")

    # 2. Hybrid search vector store
    raw_results = v_store.search(
        query_embedding=query_embedding,
        top_k=top_k,
        filter_subject_id=subject_id,
        filter_unit=unit_number,
        filter_user_id=user_id,
        query_text=query.strip(),
    )
    logger.info(
        f"Vector search returned {len(raw_results)} results "
        f"(subject_id={subject_id}, unit={unit_number}, user_id={user_id}, top_k={top_k})"
    )

    if not raw_results:
        return RetrievalResult(
            query_embedding=query_embedding,
            subject_id=subject_id,
            unit_number=unit_number,
            user_id=user_id,
        )

    # 3. Cap total context to max_context_chars
    included_chunks: List[Dict[str, Any]] = []
    running_chars = 0
    truncated = False

    for chunk in raw_results:
        chunk_len = len(chunk.get("content", ""))
        if running_chars + chunk_len > max_context_chars:
            truncated = True
            # Include partial chunk if it fits a minimum useful size (>= 100 chars)
            remaining = max_context_chars - running_chars
            if remaining >= 100:
                partial = dict(chunk)
                partial["content"] = chunk["content"][:remaining].rstrip()
                partial["char_count"] = len(partial["content"])
                included_chunks.append(partial)
                running_chars += len(partial["content"])
            break
        included_chunks.append(chunk)
        running_chars += chunk_len

    return RetrievalResult(
        chunks=included_chunks,
        query_embedding=query_embedding,
        total_chars=running_chars,
        truncated=truncated,
        subject_id=subject_id,
        unit_number=unit_number,
        user_id=user_id,
    )


def build_context_block(chunks: List[Dict[str, Any]]) -> str:
    """
    Formats retrieved chunks into a readable context string for the LLM prompt.

    Each chunk is numbered, labelled with its source document and page number.
    """
    if not chunks:
        return ""

    lines = []
    for i, chunk in enumerate(chunks, start=1):
        doc_id = chunk.get("document_id", "?")
        page = chunk.get("page_number", "?")
        topic = chunk.get("topic_name") or "General"
        v_id = chunk.get("vector_id", f"doc_{doc_id}_chk_{chunk.get('chunk_index', i)}")
        content = chunk.get("content", "").strip()
        lines.append(
            f"[Source {i} | Document ID: {doc_id} | Chunk: {v_id} | Page {page} | Topic: {topic}]\n{content}"
        )

    return "\n\n---\n\n".join(lines)


def validate_citations(
    chunks: List[Dict[str, Any]],
    citation_references: Optional[List[str]] = None
) -> List[Dict[str, Any]]:
    """
    Validates and formats retrieved chunk citations.
    Each citation item includes vector_id, document_id, page_number,
    topic_name, score, and verified flag.
    """
    validated = []
    for i, ch in enumerate(chunks, 1):
        v_id = ch.get("vector_id") or f"doc_{ch.get('document_id')}_chk_{ch.get('chunk_index', i)}"
        source_label = f"Source {i}"
        is_cited = True
        if citation_references is not None:
            is_cited = any(ref in (source_label, v_id, str(ch.get("document_id"))) for ref in citation_references)

        validated.append({
            "source_id": source_label,
            "vector_id": v_id,
            "document_id": ch.get("document_id"),
            "document_name": ch.get("document_name"),
            "page_number": ch.get("page_number", 1),
            "chunk_index": ch.get("chunk_index", 0),
            "topic_name": ch.get("topic_name") or "General",
            "score": ch.get("score", 0.0),
            "user_id": ch.get("user_id"),
            "char_count": ch.get("char_count", len(ch.get("content", ""))),
            "excerpt": ch.get("content", "")[:250].strip(),
            "is_valid": True,
            "is_cited": is_cited
        })
    return validated
