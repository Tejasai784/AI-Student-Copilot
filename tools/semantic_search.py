"""Semantic Search Tool.
Performs vector similarity search across all indexed chunks in the local vector store.
"""
from __future__ import annotations

from typing import Dict, Any, Optional
from tools.registry import BaseTool
from rag.retriever import retrieve_chunks
from tools.schemas import SemanticSearchInput


class SemanticSearchTool(BaseTool):
    name = "semantic_search"
    description = "Searches the authenticated student's uploaded textbooks, notes, and syllabus using hybrid vector + keyword retrieval."
    category = "read"
    inject_context = True
    args_model = SemanticSearchInput
    parameters_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Natural language query or topic to search for in uploaded materials."
            },
            "top_k": {
                "type": "integer",
                "description": "Number of top matching passages to return (default 4)."
            },
            "subject_id": {
                "type": "integer",
                "description": "Optional subject ID filter."
            },
            "unit_number": {
                "type": "integer",
                "description": "Optional unit number filter."
            }
        },
        "required": ["query"]
    }

    def execute(
        self,
        query: str,
        top_k: int = 4,
        subject_id: Optional[int] = None,
        unit_number: Optional[int] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        q = (query or "").strip()
        if not q:
            return {"ok": False, "error": "Search query cannot be empty."}

        ctx_db = kwargs.get("_ctx_db")
        ctx_user_id = kwargs.get("_ctx_user_id")

        res = retrieve_chunks(
            query=q,
            top_k=top_k,
            subject_id=subject_id,
            unit_number=unit_number,
            user_id=ctx_user_id,
            db=ctx_db,
        )

        matches = []
        for r in res.chunks:
            matches.append({
                "score": r.get("score", 0.0),
                "document_id": r.get("document_id"),
                "filename": r.get("filename"),
                "subject_id": r.get("subject_id"),
                "page_number": r.get("page_number"),
                "unit_number": r.get("unit_number"),
                "content": r.get("content", ""),
            })

        return {
            "ok": True,
            "query": q,
            "count": len(matches),
            "matches": matches,
            "note": "No matching course document excerpts found." if not matches else None,
        }
