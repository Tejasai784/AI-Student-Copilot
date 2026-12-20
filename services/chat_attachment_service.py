"""Chat Attachment Service for AI Academic Tutor.

Supports secure upload, validation, text extraction, multimodal payload loading,
and per-user access control for both image and document attachments in chat.
"""
from __future__ import annotations

import json
import mimetypes
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.config import settings
from backend.logging_config import logger
from rag.document_loader import DocumentExtractionError, extract_text_from_file
from services.document_service import validate_document_file
from utils.helpers import sanitize_filename

ATTACHMENT_ID_RE = re.compile(r"^[0-9a-f]{32}$")

ALLOWED_IMAGE_EXTENSIONS: Dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}

ALLOWED_DOC_EXTENSIONS: Dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".json": "application/json",
}

FORBIDDEN_EXTENSIONS = {
    ".xlsm", ".xltm", ".xla", ".xlam", ".exe", ".bat", ".cmd",
    ".sh", ".vbs", ".ps1", ".dll", ".scr", ".msi", ".jar", ".com", ".pif",
    ".html", ".htm", ".svg", ".js", ".php",
}

MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB per image
MAX_ATTACHMENTS_PER_MESSAGE = 5
MAX_ATTACHED_TEXT_CHARS = 18000
MAX_SCANNED_PDF_INLINE_BYTES = 8 * 1024 * 1024  # 8 MB inline PDF fallback


def get_chat_attachments_dir() -> Path:
    """Returns the dedicated directory for chat attachments, creating it if needed."""
    path = settings.DATA_DIR / "chat_attachments"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _is_valid_image_magic(file_bytes: bytes, ext: str) -> bool:
    """Verifies real binary magic headers for supported image formats."""
    if ext == ".png":
        return file_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in (".jpg", ".jpeg"):
        return file_bytes.startswith(b"\xff\xd8\xff")
    if ext == ".gif":
        return file_bytes.startswith((b"GIF87a", b"GIF89a"))
    if ext == ".webp":
        return len(file_bytes) >= 12 and file_bytes[:4] == b"RIFF" and file_bytes[8:12] == b"WEBP"
    return False


def validate_chat_attachment(file_bytes: bytes, original_filename: str) -> Tuple[bool, str, str, str]:
    """Validates a chat attachment (image or document).

    Returns: (is_valid, error_message, kind['image'|'document'], content_type)
    """
    if not original_filename or "\x00" in original_filename:
        return False, "Invalid filename.", "", ""
    if ".." in original_filename:
        return False, "Path traversal sequence detected in filename.", "", ""

    clean_name = Path(original_filename).name
    ext = Path(clean_name).suffix.lower()

    if ext in FORBIDDEN_EXTENSIONS:
        return False, f"File type '{ext}' is not allowed for security reasons.", "", ""

    if not file_bytes:
        return False, "The attached file is empty (0 bytes).", "", ""

    # Image branch
    if ext in ALLOWED_IMAGE_EXTENSIONS:
        if len(file_bytes) > MAX_IMAGE_SIZE_BYTES:
            size_mb = len(file_bytes) / (1024 * 1024)
            return False, f"Image exceeds the 10 MB limit ({size_mb:.1f} MB).", "", ""
        if not _is_valid_image_magic(file_bytes, ext):
            return False, f"Invalid or corrupted {ext.upper().lstrip('.')} image file.", "", ""
        return True, "", "image", ALLOWED_IMAGE_EXTENSIONS[ext]

    # Document branch (reuse existing document validator)
    if ext in ALLOWED_DOC_EXTENSIONS:
        ok, err = validate_document_file(file_bytes, clean_name)
        if not ok:
            return False, err, "", ""
        content_type = ALLOWED_DOC_EXTENSIONS.get(ext) or mimetypes.guess_type(clean_name)[0] or "application/octet-stream"
        return True, "", "document", content_type

    allowed_list = ", ".join(sorted(list(ALLOWED_IMAGE_EXTENSIONS) + list(ALLOWED_DOC_EXTENSIONS)))
    return False, f"Unsupported attachment format '{ext or '(none)'}'. Supported: {allowed_list}", "", ""


def _public_attachment_dict(meta: Dict[str, Any]) -> Dict[str, Any]:
    """Returns safe public metadata dict for API responses and message history."""
    att_id = meta["id"]
    return {
        "id": att_id,
        "filename": meta["filename"],
        "kind": meta["kind"],
        "content_type": meta["content_type"],
        "size_bytes": meta["size_bytes"],
        "preview_url": f"/api/v1/chat/attachments/{att_id}/content",
        "total_pages": meta.get("total_pages", 0),
        "char_count": meta.get("char_count", 0),
        "is_scanned_pdf": bool(meta.get("is_scanned_pdf", False)),
    }


def _meta_path(att_dir: Path, att_id: str) -> Path:
    return (att_dir / f"{att_id}.meta.json").resolve()


def _text_path(att_dir: Path, att_id: str) -> Path:
    return (att_dir / f"{att_id}.pages.json").resolve()


def save_chat_attachment(
    file_bytes: bytes,
    original_filename: str,
    user_id: int,
    content_type_hint: Optional[str] = None,
) -> Dict[str, Any]:
    """Validates, stores, and (for documents) pre-extracts text from a chat attachment."""
    ok, err, kind, detected_mime = validate_chat_attachment(file_bytes, original_filename)
    if not ok:
        raise ValueError(err)

    att_dir = get_chat_attachments_dir().resolve()
    att_id = uuid.uuid4().hex
    display_name = Path(original_filename).name
    stem = sanitize_filename(Path(display_name).stem)[:50] or "attachment"
    ext = Path(display_name).suffix.lower()
    stored_filename = f"{att_id}_{stem}{ext}"

    dest_path = (att_dir / stored_filename).resolve()
    if not dest_path.is_relative_to(att_dir):
        raise ValueError("Invalid attachment destination path.")

    dest_path.write_bytes(file_bytes)

    total_pages = 0
    char_count = 0
    is_scanned_pdf = False

    if kind == "document":
        pages: List[Dict[str, Any]] = []
        try:
            raw_pages = extract_text_from_file(dest_path, display_name)
            for p in raw_pages:
                text = str(p.get("text") or "").strip()
                if text:
                    pages.append({"page_number": p.get("page_number", 1), "text": text})
            total_pages = len(raw_pages)
            char_count = sum(len(p["text"]) for p in pages)
        except DocumentExtractionError as exc:
            if ext != ".pdf":
                dest_path.unlink(missing_ok=True)
                raise ValueError(str(exc)) from exc
            logger.warning(f"PDF extraction fallback for chat attachment '{display_name}': {exc}")

        if ext == ".pdf" and char_count == 0:
            is_scanned_pdf = True
            if len(file_bytes) > MAX_SCANNED_PDF_INLINE_BYTES:
                dest_path.unlink(missing_ok=True)
                raise ValueError(
                    "This scanned PDF has no selectable text and exceeds the 8 MB inline vision limit."
                )

        if pages:
            tp = _text_path(att_dir, att_id)
            tp.write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")

    meta: Dict[str, Any] = {
        "id": att_id,
        "filename": display_name,
        "stored_filename": stored_filename,
        "kind": kind,
        "content_type": detected_mime or (content_type_hint or "application/octet-stream"),
        "size_bytes": len(file_bytes),
        "user_id": user_id,
        "total_pages": total_pages,
        "char_count": char_count,
        "is_scanned_pdf": is_scanned_pdf,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    mp = _meta_path(att_dir, att_id)
    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    logger.info(
        f"Saved chat attachment {att_id} ({kind}, {len(file_bytes)}B, pages={total_pages}, chars={char_count}) for user_id={user_id}"
    )
    return _public_attachment_dict(meta)


def _load_meta_checked(attachment_id: str, user_id: int) -> Tuple[Path, Dict[str, Any]]:
    if not ATTACHMENT_ID_RE.match(attachment_id or ""):
        raise ValueError("Invalid attachment ID.")
    att_dir = get_chat_attachments_dir().resolve()
    mp = _meta_path(att_dir, attachment_id)
    if not mp.is_relative_to(att_dir) or not mp.exists():
        raise FileNotFoundError("Attachment not found.")
    meta = json.loads(mp.read_text(encoding="utf-8"))
    if meta.get("user_id") != user_id:
        raise PermissionError("You do not have access to this attachment.")
    return att_dir, meta


def get_attachment_file_for_user(attachment_id: str, user_id: int) -> Tuple[Path, str, str]:
    """Resolves (file_path, content_type, filename) after verifying ownership."""
    att_dir, meta = _load_meta_checked(attachment_id, user_id)
    file_path = (att_dir / meta["stored_filename"]).resolve()
    if not file_path.is_relative_to(att_dir) or not file_path.exists():
        raise FileNotFoundError("Attachment file missing on disk.")
    return file_path, meta.get("content_type", "application/octet-stream"), meta.get("filename", "file")


def delete_attachment_for_user(attachment_id: str, user_id: int) -> bool:
    """Deletes an uploaded chat attachment and its sidecars for the owning user."""
    att_dir, meta = _load_meta_checked(attachment_id, user_id)
    file_path = (att_dir / meta["stored_filename"]).resolve()
    if file_path.is_relative_to(att_dir):
        file_path.unlink(missing_ok=True)
    _text_path(att_dir, attachment_id).unlink(missing_ok=True)
    _meta_path(att_dir, attachment_id).unlink(missing_ok=True)
    return True


def load_attachments_for_chat(
    attachment_ids: List[str],
    user_id: int,
    max_text_chars: int = MAX_ATTACHED_TEXT_CHARS,
) -> Dict[str, Any]:
    """Loads attachment metadata, multimodal binary parts, extracted doc text, and citations."""
    unique_ids = list(dict.fromkeys(aid.strip() for aid in (attachment_ids or []) if aid and aid.strip()))
    if len(unique_ids) > MAX_ATTACHMENTS_PER_MESSAGE:
        raise ValueError(f"You can attach up to {MAX_ATTACHMENTS_PER_MESSAGE} files per message.")

    public_meta: List[Dict[str, Any]] = []
    media_parts: List[Dict[str, Any]] = []
    context_sections: List[str] = []
    sources: List[Dict[str, Any]] = []
    remaining_chars = max_text_chars

    doc_count = sum(1 for _ in unique_ids)
    per_doc_cap = max(2500, max_text_chars // max(1, doc_count))

    for att_id in unique_ids:
        att_dir, meta = _load_meta_checked(att_id, user_id)
        file_path = (att_dir / meta["stored_filename"]).resolve()
        if not file_path.is_relative_to(att_dir) or not file_path.exists():
            raise FileNotFoundError(f"Attached file '{meta.get('filename', att_id)}' is no longer available.")

        pub = _public_attachment_dict(meta)
        public_meta.append(pub)
        filename = meta["filename"]

        if meta["kind"] == "image":
            media_parts.append({
                "mime_type": meta["content_type"],
                "data": file_path.read_bytes(),
                "filename": filename,
            })
        else:
            tp = _text_path(att_dir, att_id)
            pages: List[Dict[str, Any]] = []
            if tp.exists():
                try:
                    pages = json.loads(tp.read_text(encoding="utf-8"))
                except Exception:
                    pages = []

            if pages and remaining_chars > 0:
                doc_budget = min(remaining_chars, per_doc_cap)
                doc_used = 0
                for page in pages:
                    pnum = page.get("page_number", 1)
                    ptext = str(page.get("text") or "").strip()
                    if not ptext:
                        continue
                    take = doc_budget - doc_used
                    if take < 80:
                        break
                    snippet = ptext[:take]
                    truncated_note = " [truncated]" if len(ptext) > take else ""
                    context_sections.append(
                        f"[Attached Document: {filename} | Page {pnum}]{truncated_note}\n{snippet}"
                    )
                    if len(sources) < 12:
                        sources.append({
                            "document_id": None,
                            "document_name": filename,
                            "filename": filename,
                            "page_number": pnum if isinstance(pnum, int) else 1,
                            "excerpt": ptext[:300].strip(),
                            "chunk_index": 0,
                            "score": 1.0,
                        })
                    doc_used += len(snippet)
                remaining_chars -= doc_used
            elif meta.get("is_scanned_pdf") and file_path.stat().st_size <= MAX_SCANNED_PDF_INLINE_BYTES:
                media_parts.append({
                    "mime_type": "application/pdf",
                    "data": file_path.read_bytes(),
                    "filename": filename,
                })
                sources.append({
                    "document_id": None,
                    "document_name": filename,
                    "filename": filename,
                    "page_number": 1,
                    "excerpt": f"Scanned PDF attached directly for visual reading ({meta['size_bytes']} bytes).",
                    "chunk_index": 0,
                    "score": 1.0,
                })

    return {
        "metadata": public_meta,
        "media_parts": media_parts,
        "context_text": "\n\n---\n\n".join(context_sections),
        "sources": sources,
    }


def extract_attachments_from_tool_calls_json(tool_calls_json: Optional[str]) -> List[Dict[str, Any]]:
    """Safely extracts stored chat attachment metadata from Message.tool_calls_json."""
    if not tool_calls_json:
        return []
    try:
        parsed = json.loads(tool_calls_json)
        if isinstance(parsed, dict) and isinstance(parsed.get("attachments"), list):
            return parsed["attachments"]
    except Exception:
        pass
    return []
