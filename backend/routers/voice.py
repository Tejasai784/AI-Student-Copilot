"""Voice Assistant & Speech API router."""
from __future__ import annotations

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from backend.deps import get_optional_current_user
from backend.schemas import ApiResponse
from database.models import User
from services.voice_service import (
    MAX_AUDIO_BYTES,
    get_voice_capabilities,
    transcribe_audio_bytes,
)

router = APIRouter(prefix="/api/v1/voice", tags=["Voice Assistant"])


@router.get("/capabilities", response_model=ApiResponse[Dict[str, Any]])
def voice_capabilities(
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Returns configured Speech-to-Text and Text-to-Speech capabilities."""
    return ApiResponse(
        success=True,
        data=get_voice_capabilities(),
        message="Voice capabilities retrieved.",
    )


@router.post("/transcribe", response_model=ApiResponse[Dict[str, Any]])
async def transcribe_voice_input(
    audio: UploadFile = File(...),
    language: str = Form("en"),
    context_hint: Optional[str] = Form(None),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """
    Accepts recorded browser/uploaded audio and returns a clean transcript using
    Gemini Multimodal Audio or OpenAI Whisper.
    """
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio file is empty.",
        )
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Audio exceeds maximum allowed size of {MAX_AUDIO_BYTES // (1024 * 1024)} MB.",
        )

    try:
        result = transcribe_audio_bytes(
            audio_bytes=audio_bytes,
            filename=audio.filename or "recording.webm",
            content_type=audio.content_type,
            language=language,
            context_hint=context_hint,
        )
        return ApiResponse(
            success=True,
            data=result,
            message="Audio transcribed successfully.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(e),
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unexpected error while transcribing audio.",
        )
