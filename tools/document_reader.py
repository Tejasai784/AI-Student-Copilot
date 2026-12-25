"""Document Reader Tool.
Enables agents to inspect uploaded academic files, examine sections, and read content.
"""
from __future__ import annotations

from typing import Dict, Any, Optional
from pathlib import Path
from tools.registry import BaseTool
from database.database import get_db
from database.crud import get_document_by_id, get_document_chunks, get_documents


from tools.schemas import DocumentReaderInput


class DocumentReaderTool(BaseTool):
    name = "document_reader"
    description = "Reads text and page segments from uploaded academic documents (PDF, DOCX, TXT, CSV)."
    category = "read"
    inject_context = True
    args_model = DocumentReaderInput
    parameters_schema = {
        "type": "object",
        "properties": {
            "document_id": {
                "type": "integer",
                "description": "The ID of the document to inspect."
            },
            "page_number": {
                "type": "integer",
                "description": "Optional specific page number to retrieve."
            },
            "max_pages": {
                "type": "integer",
                "description": "Maximum number of pages to return when page_number is omitted."
            }
        },
        "required": ["document_id"]
    }

    def execute(self, document_id: int, page_number: Optional[int] = None, max_pages: int = 5, **kwargs) -> Dict[str, Any]:
        ctx_db = kwargs.get("_ctx_db")
        ctx_user_id = kwargs.get("_ctx_user_id")

        def _run(db) -> Dict[str, Any]:
            doc = get_document_by_id(db, document_id)
            if doc and ctx_user_id is not None:
                if doc.user_id is not None and doc.user_id != ctx_user_id:
                    return {"ok": False, "error": f"Document {document_id} not accessible for current user.", "error_code": "FORBIDDEN"}
                if doc.user_id is None and ctx_user_id != 1:
                    return {"ok": False, "error": f"Document {document_id} not accessible for current user.", "error_code": "FORBIDDEN"}
            if not doc:
                all_docs = get_documents(db, user_id=ctx_user_id)
                if all_docs and document_id == 1:
                    doc = all_docs[0]
                else:
                    return {"ok": False, "error": f"No document found with ID {document_id}."}

            chunks = get_document_chunks(db, doc.id)
            if page_number is not None:
                filtered = [c for c in chunks if c.page_number == page_number]
                if not filtered:
                    return {
                        "ok": False,
                        "error": f"Page {page_number} not found in document '{doc.filename}' (total pages: {doc.total_pages})."
                    }
                content = "\n\n".join(f"[Page {c.page_number}] {c.content}" for c in filtered)
            else:
                content = "\n\n".join(f"[Page {c.page_number}] {c.content}" for c in chunks[:max_pages])

            return {
                "ok": True,
                "document_id": doc.id,
                "filename": doc.filename,
                "total_pages": doc.total_pages,
                "total_chunks": doc.total_chunks,
                "content": content
            }

        if ctx_db is not None:
            return _run(ctx_db)
        with get_db() as db:
            return _run(db)
