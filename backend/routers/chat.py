"""AI Chat, Conversations, and Resilient SSE Streaming Router."""
from __future__ import annotations

import json
import asyncio
import queue
import anyio
from typing import List, Dict, Any, Optional, AsyncGenerator
from fastapi import APIRouter, Depends, HTTPException, status, Request, Query, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from backend.config import settings
from backend.logging_config import logger
from backend.deps import get_db_session, get_optional_current_user
from backend.schemas import (
    ApiResponse,
    ChatAttachmentItem,
    ChatQueryRequest,
    ChatQueryResponse,
    CitationItem,
    ChatStreamRequest,
    ConversationCreateRequest,
    ConversationUpdateRequest,
    ConversationResponse,
    MessageResponse,
)
from database.models import User, Conversation, Message, Document
from database.crud import (
    create_conversation,
    get_conversations,
    get_conversation_by_id,
    update_conversation_title,
    delete_conversation,
    get_messages,
    add_message,
    get_student_profile,
    get_subjects,
    get_documents,
    get_memories,
)
from services.tutor_service import (
    ask_tutor,
    TutorResponse,
    ANSWER_MODES,
    DEFAULT_ANSWER_MODE,
    _build_grounded_prompt,
    _build_general_prompt,
    _build_conversational_prompt,
    _build_web_research_prompt,
    _build_sources,
    clean_tutor_answer_text,
    is_conversational_message,
    is_followup_message,
    build_retrieval_query,
    filter_relevant_chunks,
    should_use_web_research,
    merge_citation_sources,
)
from tools.web_research import perform_live_web_research
from rag.retriever import retrieve_chunks, build_context_block, RetrievalResult
from models.ai_provider import AIProviderManager
from agents.orchestrator import get_agent_orchestrator
from services.agent_execution_service import should_use_agent_workflow
from services.llm_client import get_user_preferred_provider
from services.chat_attachment_service import (
    save_chat_attachment,
    get_attachment_file_for_user,
    delete_attachment_for_user,
    load_attachments_for_chat,
    extract_attachments_from_tool_calls_json,
)

router = APIRouter(prefix="/api/v1/chat", tags=["Chat & AI Tutor"])


# ============================================================================
# Chat Attachments (Images & Documents for AI Academic Tutor)
# ============================================================================

@router.post("/attachments", response_model=ApiResponse[ChatAttachmentItem])
async def upload_chat_attachment(
    file: UploadFile = File(...),
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Uploads an image or document to attach directly to an AI Academic Tutor message."""
    user_id = _resolve_user_id(db, user)
    file_bytes = await file.read()
    filename = file.filename or "attachment"
    try:
        meta = await anyio.to_thread.run_sync(
            lambda: save_chat_attachment(
                file_bytes=file_bytes,
                original_filename=filename,
                user_id=user_id,
                content_type_hint=file.content_type,
            )
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        logger.error(f"Chat attachment upload error: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process attached file.",
        )

    return ApiResponse(
        success=True,
        data=ChatAttachmentItem(**meta),
        message=f"Attached '{meta['filename']}' successfully.",
    )


@router.get("/attachments/{attachment_id}/content")
def get_chat_attachment_content(
    attachment_id: str,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Streams an attached image or document safely for the owning student."""
    user_id = _resolve_user_id(db, user)
    try:
        file_path, media_type, filename = get_attachment_file_for_user(attachment_id, user_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    disposition = "inline" if media_type.startswith("image/") or media_type == "application/pdf" else "attachment"
    return FileResponse(
        path=file_path,
        media_type=media_type,
        filename=filename,
        content_disposition_type=disposition,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"},
    )


@router.delete("/attachments/{attachment_id}", response_model=ApiResponse[Dict[str, Any]])
def remove_chat_attachment(
    attachment_id: str,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Deletes a staged chat attachment owned by the current student."""
    user_id = _resolve_user_id(db, user)
    try:
        delete_attachment_for_user(attachment_id, user_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return ApiResponse(success=True, data={"deleted": True, "id": attachment_id})


def _resolve_user_id(db: Session, user: Optional[User]) -> int:
    """Returns authenticated user ID or resolves/seeds the default student user ID."""
    if user and user.id:
        return user.id
    from database.crud import ensure_default_user
    default_user = ensure_default_user(db)
    return default_user.id if default_user and default_user.id else 1


def _load_doc_map(db: Session, user_id: Optional[int] = None) -> Dict[int, Document]:
    """Loads document_id -> Document mapping for accurate citation filenames."""
    try:
        docs = get_documents(db, user_id=user_id)
        return {d.id: d for d in docs}
    except Exception:
        return {}


def _load_syllabus_context(
    db: Session,
    user_id: Optional[int],
    subject_id: Optional[int] = None,
) -> str:
    """Builds concise student course & syllabus summary so AI Tutor can answer syllabus & greeting prompts."""
    try:
        parts: List[str] = []
        profile = get_student_profile(db, user_id=user_id)
        if profile:
            parts.append(
                f"Student: {profile.name} ({profile.course}, {profile.branch}, {profile.year}, {profile.semester})"
            )

        subjects = get_subjects(db, user_id=user_id)
        if subject_id is not None:
            filtered = [s for s in subjects if s.id == subject_id]
            if filtered:
                subjects = filtered

        if not subjects:
            parts.append("Registered Courses / Syllabus: None added yet.")
            return "\n".join(parts)

        parts.append(f"Registered Courses & Syllabus ({len(subjects)}):")
        for subj in subjects[:8]:
            topics = sorted(subj.topics or [], key=lambda t: (t.unit_number, t.id))
            if topics:
                topic_strs = [
                    f"Unit {t.unit_number}: {t.topic_name} [{'Done' if t.is_completed else 'Pending'}]"
                    for t in topics[:12]
                ]
                parts.append(f"- {subj.name} ({subj.code}): " + "; ".join(topic_strs))
            else:
                desc = f" — {subj.description}" if subj.description else ""
                parts.append(f"- {subj.name} ({subj.code}){desc} [No syllabus topics added yet]")
        return "\n".join(parts)
    except Exception:
        return ""


def _load_recent_turns(
    db: Session,
    conversation_id: int,
    limit: int = 10,
    max_chars_per_msg: int = 3500,
    total_char_budget: int = 12000,
) -> tuple[List[Dict[str, str]], str]:
    """Loads structured recent turns (preserving full code blocks) plus plain-text fallback."""
    try:
        msgs = get_messages(db, conversation_id)
        if len(msgs) <= 1:
            return [], ""
        prior = msgs[:-1][-limit:]
        if not prior:
            return [], ""

        # Collect from newest backwards within total_char_budget so recent code stays intact
        kept_rev: List[Dict[str, str]] = []
        used_chars = 0
        for m in reversed(prior):
            role = "assistant" if str(m.role or "").lower() in ("assistant", "model") else "user"
            content = (m.content or "").strip()
            if not content:
                continue
            if len(content) > max_chars_per_msg:
                content = content[:max_chars_per_msg].rstrip() + "\n... [truncated]"
            if kept_rev and used_chars + len(content) > total_char_budget:
                break
            kept_rev.append({"role": role, "content": content})
            used_chars += len(content)

        raw_turns = list(reversed(kept_rev))
        # Ensure first turn is always 'user' (required by Gemini Content role rules)
        while raw_turns and raw_turns[0]["role"] != "user":
            raw_turns.pop(0)

        # Merge consecutive same-role entries so roles alternate cleanly
        normalized: List[Dict[str, str]] = []
        for t in raw_turns:
            if normalized and normalized[-1]["role"] == t["role"]:
                normalized[-1]["content"] = f"{normalized[-1]['content']}\n\n{t['content']}"
            else:
                normalized.append({"role": t["role"], "content": t["content"]})

        history_lines = [
            f"{'Student' if t['role'] == 'user' else 'AI Tutor'}: {t['content']}"
            for t in normalized
        ]
        return normalized, "\n".join(history_lines)
    except Exception:
        return [], ""


def _format_recent_history(db: Session, conversation_id: int, limit: int = 10) -> str:
    """Backward-compatible text history formatter with generous code-preserving limits."""
    _, history_text = _load_recent_turns(db, conversation_id, limit=limit)
    return history_text


def _load_student_memory_context(db: Session, user_id: Optional[int], limit: int = 10) -> str:
    """Loads concise non-sensitive saved student preferences/memories for the AI Tutor."""
    try:
        mems = get_memories(db, exclude_sensitive=True, user_id=user_id)
        if not mems:
            return ""
        lines = [f"- {m.key}: {m.value[:220]}" for m in mems[:limit] if m.key and m.value]
        return "\n".join(lines)
    except Exception:
        return ""


# ============================================================================
# Synchronous Chat Endpoint (Standard REST)
# ============================================================================

@router.post("/ask", response_model=ApiResponse[ChatQueryResponse])
def ask_ai_tutor(
    req: ChatQueryRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Processes an academic query (with optional image/document attachments) and LLM response."""
    user_id = _resolve_user_id(db, user)

    question_text = (req.question or "").strip()
    if not question_text and not req.attachment_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a question or attach an image/document.",
        )

    attached_bundle: Dict[str, Any] = {
        "metadata": [],
        "media_parts": [],
        "context_text": "",
        "sources": [],
    }
    if req.attachment_ids:
        try:
            attached_bundle = load_attachments_for_chat(req.attachment_ids, user_id=user_id)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
        except FileNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    attached_meta = attached_bundle["metadata"]
    if not question_text:
        names = ", ".join(a["filename"] for a in attached_meta[:2])
        question_text = f"Please analyze the attached file(s): {names}" if names else "Please analyze the attached file(s)."

    # 1. Manage Conversation
    conv = None
    if req.conversation_id:
        conv = get_conversation_by_id(db, req.conversation_id)
        if conv and not (conv.user_id == user_id or (user_id == 1 and conv.user_id is None)):
            conv = None
    if not conv:
        title_seed = question_text if question_text else (attached_meta[0]["filename"] if attached_meta else "Academic Chat")
        conv = create_conversation(
            db=db,
            user_id=user_id,
            title=title_seed[:60],
            subject_id=req.subject_id
        )

    # 2. Record User Message & release DB lock before external LLM call
    tool_meta_json = json.dumps({"attachments": attached_meta}) if attached_meta else None
    add_message(
        db=db,
        conversation_id=conv.id,
        role="user",
        content=question_text,
        tool_calls_json=tool_meta_json,
    )
    conversation_turns, history_text = _load_recent_turns(db, conv.id)
    db_docs = _load_doc_map(db, user_id=user_id)
    syllabus_context = _load_syllabus_context(db, user_id, req.subject_id)
    student_memory = _load_student_memory_context(db, user_id)
    preferred_prov = get_user_preferred_provider(db, user_id, req.preferred_provider)
    from rag.vector_store import get_vector_store
    v_store = get_vector_store()
    if v_store.count() == 0:
        v_store.hydrate_from_db(db)
    db.commit()

    # 2B. Route multi-step / planning / adaptive / tool requests via Autonomous Agent 3.0
    use_agent = req.agent_mode if req.agent_mode is not None else should_use_agent_workflow(question_text)
    if use_agent:
        res = get_agent_orchestrator().run_v3(
            db,
            user_id=user_id,
            query=question_text,
            conversation_id=conv.id,
            subject_id=req.subject_id,
            preferred_provider=preferred_prov,
            auto_approve=req.auto_approve,
            media_parts=attached_bundle["media_parts"],
            attachment_text=attached_bundle["context_text"],
            conversation_turns=conversation_turns,
        )
        agent_citations = [
            CitationItem(
                document_name=c.get("filename") or "Study Material",
                page_number=c.get("page_number") if isinstance(c.get("page_number"), int) else 1,
                excerpt=(c.get("content") or "")[:180],
                chunk_id=str(idx),
            )
            for idx, c in enumerate(res.citations or [])
        ]
        msg_meta = {
            "agent_v3": True,
            "agent_run_id": res.agent_run_id,
            "lifecycle_state": res.lifecycle_state,
            "approval_required": res.approval_required,
            "approval_id": res.approval_id,
            "approval_summary": (res.approval_preview or {}).get("subject_name") if res.approval_preview else None,
            "approval_preview": res.approval_preview,
            "verification": res.verification,
            "tool_calls": res.tool_calls,
        }
        add_message(
            db=db,
            conversation_id=conv.id,
            role="assistant",
            content=res.combined_summary,
            agent_name=res.model_used or "Autonomous Study Agent 3.0",
            tool_calls_json=json.dumps(msg_meta, default=str),
            citations_json=json.dumps([c.model_dump() for c in agent_citations]) if agent_citations else None,
        )
        db.commit()
        return ApiResponse(
            success=True,
            data=ChatQueryResponse(
                answer=res.combined_summary,
                citations=agent_citations,
                confidence_score=0.95,
                provider_used="agent_v3",
                model_used=res.model_used or "Autonomous Study Agent 3.0",
                is_fallback=False,
                context_chunks_used=len(agent_citations),
                conversation_id=conv.id,
                attachments=[ChatAttachmentItem(**m) for m in attached_meta],
                agent_run_id=res.agent_run_id,
                lifecycle_state=res.lifecycle_state,
                approval_required=res.approval_required,
                approval_id=res.approval_id,
                approval_summary=res.approval_preview.get("subject_name") if isinstance(res.approval_preview, dict) else None,
                affected_utilities=res.affected_utilities or (["Study Planner", "Tasks", "Goals", "Reminders"] if res.approval_required else []),
                approval_preview=res.approval_preview,
                tool_calls=res.tool_calls,
            ),
        )

    # 3. Call Tutor Service (RAG + Attachments + Syllabus + Memory + Multi-Turn Turns + AI Provider)
    tutor_resp: TutorResponse = ask_tutor(
        query=question_text,
        subject_id=req.subject_id,
        answer_mode=req.style,
        db_docs=db_docs,
        user_id=user_id,
        conversation_history=history_text,
        conversation_turns=conversation_turns,
        student_memory=student_memory,
        syllabus_context=syllabus_context,
        attached_context=attached_bundle["context_text"],
        attached_sources=attached_bundle["sources"],
        media_parts=attached_bundle["media_parts"],
        preferred=preferred_prov,
    )

    citations = [
        CitationItem(
            document_name=s.get("title") or s.get("filename", s.get("document_name", "Study Material")),
            page_number=s.get("page_number", 1) if isinstance(s.get("page_number"), int) else 1,
            excerpt=s.get("excerpt", ""),
            chunk_id=str(s.get("chunk_index", s.get("chunk_id", ""))),
            source_type=s.get("source_type", "web" if s.get("url") else "document"),
            url=s.get("url"),
            title=s.get("title") or s.get("document_name"),
            domain=s.get("domain"),
        )
        for s in tutor_resp.sources
    ]

    # 4. Record Assistant Message & commit so Turn 2 always sees Turn 1's reply
    add_message(
        db=db,
        conversation_id=conv.id,
        role="assistant",
        content=tutor_resp.answer,
        agent_name=tutor_resp.model_used,
        citations_json=json.dumps([c.model_dump() for c in citations]) if citations else None
    )
    db.commit()

    return ApiResponse(
        success=True,
        data=ChatQueryResponse(
            answer=tutor_resp.answer,
            citations=citations,
            confidence_score=round(tutor_resp.retrieval_score or 0.85, 2),
            provider_used=tutor_resp.source_mode,
            model_used=tutor_resp.model_used,
            is_fallback=(tutor_resp.source_mode == "offline"),
            context_chunks_used=len(citations),
            conversation_id=conv.id,
            attachments=[ChatAttachmentItem(**m) for m in attached_meta],
        )
    )


# ============================================================================
# SSE Streaming Event Generator & Endpoints (GET + POST)
# ============================================================================

async def _stream_chat_events(
    request: Request,
    question: str,
    subject_id: Optional[int],
    style: str,
    conversation_id: Optional[int],
    db: Session,
    user_id: int,
    attachment_ids: Optional[List[str]] = None,
    preferred_provider: Optional[str] = None,
    agent_mode: Optional[bool] = None,
    auto_approve: Optional[bool] = None,
) -> AsyncGenerator[dict, None]:
    """Generates SSE events with keepalive, multimodal attachments, and mid-stream fallback."""
    attached_bundle: Dict[str, Any] = {
        "metadata": [],
        "media_parts": [],
        "context_text": "",
        "sources": [],
    }
    if attachment_ids:
        try:
            attached_bundle = load_attachments_for_chat(attachment_ids, user_id=user_id)
        except Exception as exc:
            yield {
                "event": "error",
                "data": json.dumps({"code": "ATTACHMENT_ERROR", "message": str(exc)}),
            }
            return

    attached_meta = attached_bundle["metadata"]
    media_parts = attached_bundle["media_parts"]
    attached_context = attached_bundle["context_text"]
    attached_sources = attached_bundle["sources"]
    has_attachments = bool(attached_meta)

    clean_q = (question or "").strip()
    if not clean_q and has_attachments:
        names = ", ".join(a["filename"] for a in attached_meta[:2])
        clean_q = f"Please analyze the attached file(s): {names}" if names else "Please analyze the attached file(s)."

    # 1. Manage Conversation
    conv = None
    if conversation_id:
        conv = get_conversation_by_id(db, conversation_id)
        if conv and not (conv.user_id == user_id or (user_id == 1 and conv.user_id is None)):
            conv = None
    if not conv:
        title_seed = clean_q if clean_q else (attached_meta[0]["filename"] if attached_meta else "Academic Chat")
        conv = create_conversation(
            db=db,
            user_id=user_id,
            title=title_seed[:60],
            subject_id=subject_id
        )

    # 2. Record User Message and commit immediately so no SQLite write lock is held during streaming
    tool_meta_json = json.dumps({"attachments": attached_meta}) if attached_meta else None
    add_message(
        db=db,
        conversation_id=conv.id,
        role="user",
        content=clean_q,
        tool_calls_json=tool_meta_json,
    )
    conversation_turns, history_text = _load_recent_turns(db, conv.id)
    db_docs = _load_doc_map(db, user_id=user_id)
    syllabus_context = _load_syllabus_context(db, user_id, subject_id)
    student_memory = _load_student_memory_context(db, user_id)
    preferred_prov = get_user_preferred_provider(db, user_id, preferred_provider)
    conv_id = conv.id
    from rag.vector_store import get_vector_store
    v_store = get_vector_store()
    if v_store.count() == 0:
        v_store.hydrate_from_db(db)
    db.commit()

    try:
        use_agent = agent_mode if agent_mode is not None else should_use_agent_workflow(clean_q)
        if use_agent:
            ev_q: "queue.Queue[tuple[str, Any]]" = queue.Queue()
            is_in_memory_sqlite = (
                db.bind is not None and str(getattr(db.bind, "url", "")).endswith(":memory:")
            )

            def _on_agent_event(ev_type: str, payload: Dict[str, Any]) -> None:
                ev_q.put((ev_type, payload))

            if is_in_memory_sqlite:
                res = get_agent_orchestrator().run_v3(
                    db,
                    user_id=user_id,
                    query=clean_q,
                    conversation_id=conv_id,
                    subject_id=subject_id,
                    preferred_provider=preferred_prov,
                    auto_approve=auto_approve,
                    on_event=_on_agent_event,
                    media_parts=media_parts,
                    attachment_text=attached_context,
                    conversation_turns=conversation_turns,
                )
                while not ev_q.empty():
                    ev_t, ev_p = ev_q.get_nowait()
                    yield {"event": ev_t, "data": json.dumps(ev_p, default=str)}
            else:
                result_holder: Dict[str, Any] = {}

                def _worker() -> None:
                    try:
                        result_holder["res"] = get_agent_orchestrator().run_v3(
                            db,
                            user_id=user_id,
                            query=clean_q,
                            conversation_id=conv_id,
                            subject_id=subject_id,
                            preferred_provider=preferred_prov,
                            auto_approve=auto_approve,
                            on_event=_on_agent_event,
                            media_parts=media_parts,
                            attachment_text=attached_context,
                            conversation_turns=conversation_turns,
                        )
                    except Exception as w_exc:
                        result_holder["err"] = w_exc
                    finally:
                        ev_q.put(("__WORKER_DONE__", None))

                worker_task = asyncio.create_task(anyio.to_thread.run_sync(_worker))
                while True:
                    drained = False
                    while not ev_q.empty():
                        ev_t, ev_p = ev_q.get_nowait()
                        if ev_t == "__WORKER_DONE__":
                            drained = True
                            break
                        yield {"event": ev_t, "data": json.dumps(ev_p, default=str)}
                    if drained:
                        break
                    await asyncio.sleep(0.03)
                await worker_task
                if "err" in result_holder:
                    raise result_holder["err"]
                res = result_holder["res"]

            answer_text = res.combined_summary or ""
            # Stream final answer tokens cleanly
            words = answer_text.split(" ")
            for idx_w in range(0, len(words), 6):
                chunk_txt = " ".join(words[idx_w : idx_w + 6])
                if idx_w + 6 < len(words):
                    chunk_txt += " "
                yield {"event": "token", "data": json.dumps({"text": chunk_txt})}

            agent_sources = [
                {
                    "filename": c.get("filename") or "Study Material",
                    "page_number": c.get("page_number") or 1,
                    "excerpt": (c.get("content") or "")[:180],
                }
                for c in (res.citations or [])
            ]
            if agent_sources:
                yield {"event": "source", "data": json.dumps({"sources": agent_sources})}

            msg_meta = {
                "agent_v3": True,
                "agent_run_id": res.agent_run_id,
                "lifecycle_state": res.lifecycle_state,
                "approval_required": res.approval_required,
                "approval_id": res.approval_id,
                "approval_summary": (res.approval_preview or {}).get("subject_name") if isinstance(res.approval_preview, dict) else None,
                "affected_utilities": res.affected_utilities or (["Study Planner", "Tasks", "Goals", "Reminders"] if res.approval_required else []),
                "approval_preview": res.approval_preview,
                "verification": res.verification,
                "tool_calls": res.tool_calls,
            }
            assistant_msg = add_message(
                db=db,
                conversation_id=conv_id,
                role="assistant",
                content=answer_text,
                agent_name=res.model_used or "Autonomous Study Agent 3.0",
                tool_calls_json=json.dumps(msg_meta, default=str),
                citations_json=json.dumps(agent_sources) if agent_sources else None,
            )
            db.commit()

            yield {
                "event": "done",
                "data": json.dumps({
                    "conversation_id": conv_id,
                    "message_id": assistant_msg.id,
                    "model_used": res.model_used or "Autonomous Study Agent 3.0",
                    "total_chars": len(answer_text),
                    "finish_reason": "stop",
                    "agent_v3": True,
                    "run_id": res.agent_run_id,
                    "lifecycle_state": res.lifecycle_state,
                    "approval_required": res.approval_required,
                    "approval_id": res.approval_id,
                    "affected_utilities": msg_meta["affected_utilities"],
                    "approval_preview": res.approval_preview,
                    "verification": res.verification,
                    "tool_calls": res.tool_calls,
                }, default=str),
            }
            return

        has_history = bool(conversation_turns)
        is_followup = is_followup_message(clean_q, has_history=has_history)
        retrieval_query = build_retrieval_query(
            clean_q,
            conversation_turns=conversation_turns,
            conversation_history=history_text,
        )
        is_greeting = is_conversational_message(clean_q) and not has_attachments
        mode_instruction = ANSWER_MODES.get(style, ANSWER_MODES[DEFAULT_ANSWER_MODE])
        sources: List[Dict[str, Any]] = []
        needs_web = False

        if is_greeting:
            yield {
                "event": "status",
                "data": json.dumps({"stage": "thinking", "message": "Understanding greeting & workspace context..."})
            }
            yield {
                "event": "agent_step",
                "data": json.dumps({
                    "agent": "AI Tutor",
                    "action": "Thinking through conversational prompt and enrolled courses"
                })
            }
            system_prompt, user_prompt = _build_conversational_prompt(
                clean_q, mode_instruction, syllabus_context=syllabus_context
            )
        else:
            # Event: Initial Status
            status_msg = (
                "Analyzing attached files & searching course notes..."
                if has_attachments
                else (
                    "Checking previous conversation & course notes..."
                    if is_followup
                    else "Searching course materials..."
                )
            )
            yield {
                "event": "status",
                "data": json.dumps({"stage": "retrieving", "message": status_msg})
            }

            # 3. Retrieve relevant chunks (RAG) off the event loop (enriched on follow-ups)
            retrieval: RetrievalResult = await anyio.to_thread.run_sync(
                lambda: retrieve_chunks(
                    query=retrieval_query,
                    top_k=settings.RAG_TOP_K,
                    subject_id=subject_id,
                    user_id=user_id,
                )
            )
            relevant_chunks = filter_relevant_chunks(retrieval_query, retrieval.chunks)
            rag_sources = _build_sources(relevant_chunks, db_docs) if relevant_chunks else []
            sources = merge_citation_sources(attached_sources, rag_sources)
            has_material = bool(relevant_chunks or (attached_context and attached_context.strip()))

            # 3B. Automatic real-time web research (skipped on conversational follow-ups unless explicitly asked)
            needs_web = should_use_web_research(
                clean_q,
                relevant_chunks=relevant_chunks,
                has_attachments=has_attachments,
                syllabus_context=syllabus_context,
                has_history=has_history,
            )
            web_context_block = ""
            if needs_web:
                yield {
                    "event": "status",
                    "data": json.dumps({
                        "stage": "searching_web",
                        "message": "Researching multiple live websites & external sources...",
                    }),
                }
                yield {
                    "event": "agent_step",
                    "data": json.dumps({
                        "agent": "AI Tutor",
                        "action": "Searching live web sources and extracting key references",
                    }),
                }
                try:
                    web_res = await anyio.to_thread.run_sync(
                        lambda: perform_live_web_research(clean_q, max_results=4, fetch_pages=True)
                    )
                    web_sources = web_res.get("sources") or []
                    web_context_block = (web_res.get("context_block") or "").strip()
                    if web_sources:
                        sources = merge_citation_sources(sources, web_sources)
                except Exception as w_exc:
                    logger.warning(f"Stream live web research skipped cleanly: {w_exc}")

            # Event: Sources / Citations (attached + RAG + live web sources)
            if sources:
                yield {
                    "event": "source",
                    "data": json.dumps({"sources": sources})
                }

            # Event: Agent Step
            if not needs_web:
                yield {
                    "event": "agent_step",
                    "data": json.dumps({
                        "agent": "AI Tutor",
                        "action": (
                            "Examining attached images/documents alongside syllabus context"
                            if has_attachments
                            else "Thinking through syllabus context, retrieved notes, and academic concepts"
                        )
                    })
                }

            # 4. Prompt Assembly
            sections: List[str] = []
            if attached_context and attached_context.strip():
                sections.append(f"ATTACHED FILES IN THIS MESSAGE:\n{attached_context.strip()}")
            if relevant_chunks:
                sections.append(build_context_block(relevant_chunks))
            rag_context_block = "\n\n---\n\n".join(sections)

            if needs_web:
                system_prompt, user_prompt = _build_web_research_prompt(
                    clean_q,
                    web_context_block,
                    mode_instruction,
                    rag_context_block=rag_context_block,
                    syllabus_context=syllabus_context,
                )
            elif has_material:
                system_prompt, user_prompt = _build_grounded_prompt(
                    clean_q, rag_context_block, mode_instruction, syllabus_context=syllabus_context
                )
            else:
                system_prompt, user_prompt = _build_general_prompt(
                    clean_q, mode_instruction, syllabus_context=syllabus_context
                )

            if media_parts:
                system_prompt += (
                    "\n\nThe student attached image(s) or scanned document(s) to this message. "
                    "Inspect every visual detail carefully (equations, diagrams, handwriting, code, screenshots) and answer directly."
                )

        if student_memory:
            system_prompt += f"\n\nSTUDENT LEARNING PREFERENCES & SAVED MEMORY:\n{student_memory}"
        if is_followup:
            system_prompt += (
                "\n\nFOLLOW-UP DETECTED: The student's latest message appears to follow up on the previous conversation turns. "
                "Directly address, correct, refine, or continue the exact topic/code discussed earlier — verify correctness and edge cases before answering."
            )
        if history_text and not conversation_turns:
            user_prompt = f"RECENT CONVERSATION HISTORY:\n{history_text}\n\n{user_prompt}"

        # Event: Status (generating)
        yield {
            "event": "status",
            "data": json.dumps({"stage": "generating", "message": "Streaming answer tokens..."})
        }

        # 5. Resilient token generation off the asyncio event loop
        mgr = AIProviderManager()
        full_answer = ""
        current_model = "local"
        _SENTINEL = object()
        stream_kwargs: Dict[str, Any] = {}
        if media_parts:
            stream_kwargs["media_parts"] = media_parts
        if needs_web:
            stream_kwargs["enable_web_search"] = True
        if conversation_turns:
            stream_kwargs["conversation_turns"] = conversation_turns
        stream_iter = mgr.stream_text_with_resilience(
            prompt=user_prompt,
            system_instruction=system_prompt,
            temperature=0.3,
            max_tokens=3000,
            preferred=preferred_prov,
            **stream_kwargs,
        )

        try:
            while True:
                if await request.is_disconnected():
                    logger.info("Client disconnected from chat stream.")
                    return

                item = await anyio.to_thread.run_sync(next, stream_iter, _SENTINEL)
                if item is _SENTINEL:
                    break

                itype = item.get("type")
                if itype == "provider_info":
                    current_model = item.get("model", current_model)
                    yield {
                        "event": "status",
                        "data": json.dumps({
                            "stage": "generating",
                            "provider": item.get("provider"),
                            "model": current_model
                        })
                    }
                elif itype == "token":
                    token_text = item.get("text", "")
                    full_answer += token_text
                    yield {
                        "event": "token",
                        "data": json.dumps({"text": token_text})
                    }
                elif itype == "web_sources":
                    extra_web = item.get("sources") or []
                    if extra_web:
                        sources = merge_citation_sources(sources, extra_web)
                        yield {
                            "event": "source",
                            "data": json.dumps({"sources": sources})
                        }
                elif itype == "provider_switch":
                    # Clear partial text so fallback starts clean without splicing
                    full_answer = ""
                    current_model = item.get("to_provider", "Offline")
                    yield {
                        "event": "provider_switch",
                        "data": json.dumps(item)
                    }
                elif itype == "done":
                    current_model = item.get("model", current_model)
        finally:
            if hasattr(stream_iter, "close"):
                try:
                    stream_iter.close()
                except Exception:
                    pass

        # 6. Record cleaned Assistant Message in DB (no inline (Source N) clutter or malformed headings)
        cleaned_answer = clean_tutor_answer_text(full_answer)
        assistant_msg = add_message(
            db=db,
            conversation_id=conv_id,
            role="assistant",
            content=cleaned_answer,
            agent_name=current_model,
            citations_json=json.dumps(sources) if sources else None
        )
        db.commit()

        # Event: Done
        yield {
            "event": "done",
            "data": json.dumps({
                "conversation_id": conv_id,
                "message_id": assistant_msg.id,
                "model_used": current_model,
                "total_chars": len(cleaned_answer),
                "finish_reason": "stop"
            })
        }

    except Exception as exc:
        logger.error(f"Error in chat stream: {exc}", exc_info=True)
        yield {
            "event": "error",
            "data": json.dumps({
                "code": "STREAMING_ERROR",
                "message": f"Streaming generation error: {str(exc)}"
            })
        }


@router.get("/stream")
async def stream_chat_get(
    request: Request,
    question: str = Query(..., min_length=1),
    subject_id: Optional[int] = Query(None),
    style: str = Query("Simple explanation"),
    conversation_id: Optional[int] = Query(None),
    preferred_provider: Optional[str] = Query(None),
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Server-Sent Events (SSE) streaming endpoint for AI Tutor (GET query params)."""
    user_id = _resolve_user_id(db, user)
    return EventSourceResponse(
        _stream_chat_events(
            request=request,
            question=question,
            subject_id=subject_id,
            style=style,
            conversation_id=conversation_id,
            db=db,
            user_id=user_id,
            preferred_provider=preferred_provider,
        ),
        ping=15,
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


@router.post("/stream")
async def stream_chat_post(
    request: Request,
    body: ChatStreamRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Server-Sent Events (SSE) streaming endpoint for AI Tutor (POST JSON body)."""
    if not (body.question or "").strip() and not body.attachment_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a question or attach an image/document.",
        )
    user_id = _resolve_user_id(db, user)
    return EventSourceResponse(
        _stream_chat_events(
            request=request,
            question=body.question,
            subject_id=body.subject_id,
            style=body.style,
            conversation_id=body.conversation_id,
            db=db,
            user_id=user_id,
            attachment_ids=body.attachment_ids,
            preferred_provider=body.preferred_provider,
            agent_mode=body.agent_mode,
            auto_approve=body.auto_approve,
        ),
        ping=15,
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


# ============================================================================
# Conversation Management Endpoints (CRUD)
# ============================================================================

@router.get("/conversations", response_model=ApiResponse[List[ConversationResponse]])
def list_conversations(
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Retrieves all chat conversations for the current student."""
    user_id = _resolve_user_id(db, user)
    convs = get_conversations(db, user_id=user_id)
    return ApiResponse(
        success=True,
        data=[ConversationResponse.model_validate(c) for c in convs]
    )


@router.post("/conversations", response_model=ApiResponse[ConversationResponse])
def create_new_conversation(
    req: Optional[ConversationCreateRequest] = None,
    title: Optional[str] = None,
    subject_id: Optional[int] = None,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Creates a new chat session."""
    user_id = _resolve_user_id(db, user)
    t = (req.title if req and req.title else title) or "New Conversation"
    s_id = (req.subject_id if req and req.subject_id is not None else subject_id)
    conv = create_conversation(db=db, user_id=user_id, title=t, subject_id=s_id)
    return ApiResponse(success=True, data=ConversationResponse.model_validate(conv))


@router.get("/conversations/{conversation_id}", response_model=ApiResponse[ConversationResponse])
def get_conversation_details(
    conversation_id: int,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Retrieves metadata for a specific conversation."""
    user_id = _resolve_user_id(db, user)
    conv = get_conversation_by_id(db, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if conv.user_id and conv.user_id != user_id and not (user_id == 1 and conv.user_id is None):
        raise HTTPException(status_code=403, detail="Not authorized to access this conversation.")
    return ApiResponse(success=True, data=ConversationResponse.model_validate(conv))


@router.patch("/conversations/{conversation_id}", response_model=ApiResponse[ConversationResponse])
def update_conversation(
    conversation_id: int,
    req: ConversationUpdateRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Renames or updates an existing chat conversation."""
    user_id = _resolve_user_id(db, user)
    conv = get_conversation_by_id(db, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if conv.user_id and conv.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to edit this conversation.")
    updated = update_conversation_title(db, conversation_id, req.title)
    return ApiResponse(success=True, data=ConversationResponse.model_validate(updated))


@router.delete("/conversations/{conversation_id}", response_model=ApiResponse[Dict[str, Any]])
def remove_conversation(
    conversation_id: int,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Deletes a chat conversation and all associated messages."""
    user_id = _resolve_user_id(db, user)
    conv = get_conversation_by_id(db, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if conv.user_id and conv.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to delete this conversation.")
    delete_conversation(db, conversation_id)
    return ApiResponse(success=True, data={"deleted": True, "conversation_id": conversation_id})



@router.get("/conversations/{conversation_id}/messages", response_model=ApiResponse[List[MessageResponse]])
def get_conversation_history(
    conversation_id: int,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Retrieves message history for a conversation."""
    user_id = _resolve_user_id(db, user)
    conv = get_conversation_by_id(db, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if conv.user_id and conv.user_id != user_id and not (user_id == 1 and conv.user_id is None):
        raise HTTPException(status_code=403, detail="Not authorized to view this conversation.")
    msgs = get_messages(db, conversation_id=conversation_id)
    results: List[MessageResponse] = []
    for m in msgs:
        resp = MessageResponse.model_validate(m)
        raw_atts = extract_attachments_from_tool_calls_json(m.tool_calls_json)
        if raw_atts:
            resp.attachments = [ChatAttachmentItem(**a) for a in raw_atts if isinstance(a, dict) and a.get("id")]
        results.append(resp)
    return ApiResponse(
        success=True,
        data=results
    )
