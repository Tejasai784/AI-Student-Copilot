"""Multi-Language Online Coding IDE Router (Programiz-style Compiler & Playground)."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.orm import Session

from backend.deps import get_db_session, get_optional_current_user
from backend.schemas import (
    ApiResponse,
    CodeAnalyzeStdinRequest,
    CodeAnalyzeStdinResponse,
    CodeExecuteRequest,
    CodeExecuteResponse,
    CodeInteractiveStepRequest,
    CodeInteractiveStepResponse,
    CodeProgramCreateRequest,
    CodeProgramResponse,
    CodeProgramUpdateRequest,
    CodeTestCaseItem,
    CodeTestRunRequest,
    CodeTestRunResponse,
)
from database.crud import ensure_default_user
from database.models import CodeProgram, User
from services.code_execution_service import (
    SUPPORTED_LANGUAGES,
    analyze_stdin_requirements,
    execute_code,
    get_local_runtime_cmd,
    list_supported_languages,
    run_python_interactive_step,
    run_sample_test_cases,
)

router = APIRouter(prefix="/api/v1/code", tags=["Online Code IDE"])


def _resolve_user_id(db: Session, user: Optional[User]) -> int:
    if user and user.id:
        return user.id
    default_user = ensure_default_user(db)
    return default_user.id if default_user and default_user.id else 1


def _serialize_program(row: CodeProgram) -> CodeProgramResponse:
    parsed_cases: List[CodeTestCaseItem] = []
    if row.test_cases_json:
        try:
            raw = json.loads(row.test_cases_json)
            if isinstance(raw, list):
                for idx, item in enumerate(raw):
                    if isinstance(item, dict):
                        parsed_cases.append(
                            CodeTestCaseItem(
                                id=str(item.get("id") or f"tc-{idx + 1}"),
                                name=str(item.get("name") or f"Test Case {idx + 1}"),
                                input=str(item.get("input") or ""),
                                expected_output=str(item.get("expected_output") or ""),
                            )
                        )
        except Exception:
            parsed_cases = []

    return CodeProgramResponse(
        id=row.id,
        title=row.title,
        language=row.language,
        code=row.code or "",
        stdin=row.stdin or "",
        companion_html=row.companion_html,
        test_cases=parsed_cases,
        last_output=row.last_output,
        last_status=row.last_status,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _check_program_owner(row: Optional[CodeProgram], user_id: int) -> CodeProgram:
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved program not found.")
    if row.user_id != user_id and not (user_id == 1 and row.user_id is None):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this program.")
    return row


@router.get("/languages", response_model=ApiResponse[List[Dict[str, Any]]])
def get_code_languages():
    """Returns supported languages, versions, Monaco IDs, starter templates, and sample test cases."""
    return ApiResponse(success=True, data=list_supported_languages())


@router.post("/execute", response_model=ApiResponse[CodeExecuteResponse])
async def execute_student_code(
    req: CodeExecuteRequest,
    _db: Session = Depends(get_db_session),
    _user: Optional[User] = Depends(get_optional_current_user),
):
    """Executes code in a sandboxed remote compiler (Wandbox/Judge0), in-memory SQLite, or preview mode."""
    lang = req.language.strip().lower()
    if lang not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported language '{req.language}'.",
        )
    result = await anyio.to_thread.run_sync(lambda: execute_code(lang, req.code, req.stdin))
    return ApiResponse(success=True, data=CodeExecuteResponse(**result))


@router.post("/analyze-stdin", response_model=ApiResponse[CodeAnalyzeStdinResponse])
def analyze_code_stdin(
    req: CodeAnalyzeStdinRequest,
    _user: Optional[User] = Depends(get_optional_current_user),
):
    """Detects whether code reads interactive input and extracts prompt labels across all executable languages."""
    lang = req.language.strip().lower()
    if lang not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported language '{req.language}'.",
        )
    info = analyze_stdin_requirements(lang, req.code)
    return ApiResponse(success=True, data=CodeAnalyzeStdinResponse(**info))


@router.post("/interactive-step", response_model=ApiResponse[CodeInteractiveStepResponse])
async def run_interactive_step(
    req: CodeInteractiveStepRequest,
    _user: Optional[User] = Depends(get_optional_current_user),
):
    """Runs remote Python interactively via sentinel input() replay (used when local WS runtime is disabled)."""
    lang = req.language.strip().lower()
    if lang != "python":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Remote step-by-step interactive input currently supports Python; other languages use prompt-driven stdin.",
        )
    result = await anyio.to_thread.run_sync(lambda: run_python_interactive_step(req.code, req.inputs))
    return ApiResponse(success=True, data=CodeInteractiveStepResponse(**result))


@router.websocket("/ws/interactive")
async def websocket_interactive_run(ws: WebSocket):
    """Streams real-time bidirectional stdin/stdout over WebSocket for local Python/Node interactive runs.

    Automatically disabled in production unless CODE_IDE_ALLOW_LOCAL_INTERACTIVE=true is explicitly set.
    """
    import subprocess

    await ws.accept()
    proc: Optional[subprocess.Popen] = None
    tmp_dir: Optional[str] = None
    reader_task: Optional[asyncio.Task] = None
    stop_flag = threading.Event()

    async def _send_json(payload: Dict[str, Any]) -> None:
        try:
            await ws.send_json(payload)
        except Exception:
            pass

    try:
        start_msg = await asyncio.wait_for(ws.receive_json(), timeout=10.0)
        if not isinstance(start_msg, dict) or start_msg.get("type") != "start":
            await _send_json({"type": "error", "data": "Expected {type: 'start', language, code}."})
            return

        lang = str(start_msg.get("language") or "").strip().lower()
        code = str(start_msg.get("code") or "")
        if len(code) > 65000:
            await _send_json({"type": "error", "data": "Code exceeds maximum size limit (65 KB)."})
            return

        ext = SUPPORTED_LANGUAGES.get(lang, {}).get("extension", "txt")
        tmp_dir = tempfile.mkdtemp(prefix="asip_ide_")
        script_path = os.path.join(tmp_dir, f"main.{ext}")
        cmd = get_local_runtime_cmd(lang, script_path)
        if not cmd:
            await _send_json({
                "type": "fallback",
                "reason": f"Local interactive runtime unavailable for '{lang}'. Switching to remote interactive mode.",
            })
            return

        with open(script_path, "w", encoding="utf-8") as fh:
            fh.write(code)

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"

        t0 = time.perf_counter()
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=tmp_dir,
            env=env,
            bufsize=0,
        )
        await _send_json({
            "type": "started",
            "language": lang,
            "engine_used": f"Local Interactive ({SUPPORTED_LANGUAGES[lang]['label']})",
        })

        loop = asyncio.get_running_loop()
        out_queue: "asyncio.Queue[Optional[Dict[str, Any]]]" = asyncio.Queue()

        def _read_pipe(pipe, stream_kind: str) -> None:
            try:
                while not stop_flag.is_set():
                    chunk = pipe.read(256)
                    if not chunk:
                        break
                    text = chunk.decode("utf-8", errors="replace")
                    loop.call_soon_threadsafe(out_queue.put_nowait, {"type": stream_kind, "data": text})
            except Exception:
                pass
            finally:
                loop.call_soon_threadsafe(out_queue.put_nowait, {"type": f"__eof_{stream_kind}"})

        t_out = threading.Thread(target=_read_pipe, args=(proc.stdout, "stdout"), daemon=True)
        t_err = threading.Thread(target=_read_pipe, args=(proc.stderr, "stderr"), daemon=True)
        t_out.start()
        t_err.start()

        async def _pump_output() -> None:
            eofs = 0
            while eofs < 2:
                ev = await out_queue.get()
                if ev is None:
                    break
                if ev["type"].startswith("__eof_"):
                    eofs += 1
                    continue
                await _send_json(ev)
            exit_code = proc.wait(timeout=3) if proc else 0
            elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
            status_label = "Accepted" if exit_code == 0 else "Runtime Error"
            await _send_json({
                "type": "exit",
                "exit_code": exit_code,
                "status": status_label,
                "time_ms": elapsed_ms,
                "engine_used": f"Local Interactive ({SUPPORTED_LANGUAGES[lang]['label']})",
            })

        reader_task = asyncio.create_task(_pump_output())
        deadline = time.monotonic() + 60.0

        while not reader_task.done():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                await _send_json({"type": "stderr", "data": "\n[Time Limit Exceeded — stopped after 60s]\n"})
                break
            try:
                msg = await asyncio.wait_for(ws.receive_json(), timeout=min(0.25, remaining))
            except asyncio.TimeoutError:
                continue
            except WebSocketDisconnect:
                break

            if not isinstance(msg, dict):
                continue
            mtype = msg.get("type")
            if mtype == "stdin" and proc.stdin is not None and proc.poll() is None:
                data = str(msg.get("data") or "")
                try:
                    proc.stdin.write(data.encode("utf-8"))
                    proc.stdin.flush()
                except Exception:
                    break
            elif mtype == "stop":
                await _send_json({"type": "stderr", "data": "\n[Stopped by user]\n"})
                break

        if not reader_task.done():
            stop_flag.set()
            if proc and proc.poll() is None:
                proc.kill()
            try:
                await asyncio.wait_for(reader_task, timeout=2.0)
            except Exception:
                reader_task.cancel()
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        await _send_json({"type": "error", "data": f"Interactive session error: {exc}"})
    finally:
        stop_flag.set()
        if reader_task and not reader_task.done():
            reader_task.cancel()
        if proc and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        try:
            await ws.close()
        except Exception:
            pass


@router.post("/test-cases/run", response_model=ApiResponse[CodeTestRunResponse])
async def run_program_test_cases(
    req: CodeTestRunRequest,
    _db: Session = Depends(get_db_session),
    _user: Optional[User] = Depends(get_optional_current_user),
):
    """Executes code against sample test cases and returns per-case pass/fail diffs."""
    lang = req.language.strip().lower()
    if lang not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported language '{req.language}'.",
        )
    if not req.test_cases:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Add at least one sample test case before running tests.",
        )
    raw_cases = [tc.model_dump() for tc in req.test_cases]
    result = await anyio.to_thread.run_sync(lambda: run_sample_test_cases(lang, req.code, raw_cases))
    return ApiResponse(success=True, data=CodeTestRunResponse(**result))


@router.get("/programs", response_model=ApiResponse[List[CodeProgramResponse]])
def list_saved_programs(
    language: Optional[str] = Query(None),
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Lists saved code programs scoped strictly to the current student."""
    user_id = _resolve_user_id(db, user)
    if user_id == 1:
        q = db.query(CodeProgram).filter((CodeProgram.user_id == 1) | CodeProgram.user_id.is_(None))
    else:
        q = db.query(CodeProgram).filter(CodeProgram.user_id == user_id)
    if language:
        q = q.filter(CodeProgram.language == language.strip().lower())
    rows = q.order_by(CodeProgram.updated_at.desc(), CodeProgram.id.desc()).all()
    return ApiResponse(success=True, data=[_serialize_program(r) for r in rows])


@router.post("/programs", response_model=ApiResponse[CodeProgramResponse])
def create_saved_program(
    req: CodeProgramCreateRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Saves a new student program and its test cases."""
    user_id = _resolve_user_id(db, user)
    lang = req.language.strip().lower()
    if lang not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported language '{req.language}'.",
        )
    row = CodeProgram(
        user_id=user_id,
        title=req.title.strip(),
        language=lang,
        code=req.code,
        stdin=req.stdin,
        companion_html=req.companion_html,
        test_cases_json=json.dumps([tc.model_dump() for tc in req.test_cases]),
        last_output=req.last_output,
        last_status=req.last_status,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return ApiResponse(success=True, data=_serialize_program(row), message="Program saved.")


@router.get("/programs/{program_id}", response_model=ApiResponse[CodeProgramResponse])
def get_saved_program(
    program_id: int,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Retrieves a single saved code program owned by the current student."""
    user_id = _resolve_user_id(db, user)
    row = _check_program_owner(db.query(CodeProgram).filter(CodeProgram.id == program_id).first(), user_id)
    return ApiResponse(success=True, data=_serialize_program(row))


@router.put("/programs/{program_id}", response_model=ApiResponse[CodeProgramResponse])
def update_saved_program(
    program_id: int,
    req: CodeProgramUpdateRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Updates an existing saved program owned by the current student."""
    user_id = _resolve_user_id(db, user)
    row = _check_program_owner(db.query(CodeProgram).filter(CodeProgram.id == program_id).first(), user_id)

    if req.title is not None:
        row.title = req.title.strip()
    if req.language is not None:
        lang = req.language.strip().lower()
        if lang not in SUPPORTED_LANGUAGES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported language '{req.language}'.")
        row.language = lang
    if req.code is not None:
        row.code = req.code
    if req.stdin is not None:
        row.stdin = req.stdin
    if req.companion_html is not None:
        row.companion_html = req.companion_html
    if req.test_cases is not None:
        row.test_cases_json = json.dumps([tc.model_dump() for tc in req.test_cases])
    if req.last_output is not None:
        row.last_output = req.last_output
    if req.last_status is not None:
        row.last_status = req.last_status

    db.commit()
    db.refresh(row)
    return ApiResponse(success=True, data=_serialize_program(row), message="Program updated.")


@router.delete("/programs/{program_id}", response_model=ApiResponse[Dict[str, Any]])
def delete_saved_program(
    program_id: int,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Deletes a saved program owned by the current student."""
    user_id = _resolve_user_id(db, user)
    row = _check_program_owner(db.query(CodeProgram).filter(CodeProgram.id == program_id).first(), user_id)
    db.delete(row)
    db.commit()
    return ApiResponse(success=True, data={"deleted": True, "id": program_id})
