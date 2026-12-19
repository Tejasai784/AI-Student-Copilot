"""Voice Assistant Service (Speech-to-Text via Gemini Multimodal Audio & OpenAI Whisper)."""
from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any, Dict, Optional

from backend.config import settings
from backend.logging_config import logger


MAX_AUDIO_BYTES = 15 * 1024 * 1024  # 15 MB

EXTENSION_TO_MIME: Dict[str, str] = {
    ".webm": "audio/webm",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".mpeg": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
}

ALLOWED_AUDIO_MIMES = set(EXTENSION_TO_MIME.values()) | {
    "audio/x-wav",
    "audio/wave",
    "audio/x-m4a",
    "audio/mp3",
    "video/webm",  # some browsers wrap MediaRecorder audio-only streams as video/webm
}


def resolve_audio_mime(filename: str, content_type: Optional[str]) -> str:
    """Validates and normalizes an uploaded audio MIME type or file extension."""
    raw_mime = (content_type or "").split(";")[0].strip().lower()
    ext = Path(filename or "").suffix.lower()

    if raw_mime in ALLOWED_AUDIO_MIMES:
        if raw_mime == "video/webm":
            return "audio/webm"
        if raw_mime in {"audio/x-wav", "audio/wave"}:
            return "audio/wav"
        if raw_mime == "audio/x-m4a":
            return "audio/mp4"
        if raw_mime == "audio/mp3":
            return "audio/mpeg"
        return raw_mime

    if ext in EXTENSION_TO_MIME:
        return EXTENSION_TO_MIME[ext]

    raise ValueError(
        "Unsupported audio format. Accepted formats: webm, wav, mp3, ogg, m4a, aac, flac."
    )


def get_voice_capabilities() -> Dict[str, Any]:
    """Reports live backend + browser voice assistant capabilities."""
    settings.reload()
    gemini_configured = bool(settings.GEMINI_API_KEY)
    openai_configured = bool(settings.OPENAI_API_KEY)

    preferred_cloud = "none"
    if gemini_configured:
        preferred_cloud = "gemini"
    elif openai_configured:
        preferred_cloud = "openai"

    return {
        "cloud_stt_available": gemini_configured or openai_configured,
        "preferred_cloud_stt": preferred_cloud,
        "max_file_size_mb": MAX_AUDIO_BYTES // (1024 * 1024),
        "supported_formats": ["webm", "wav", "mp3", "ogg", "m4a", "flac"],
        "tts_strategy": "browser_streaming_speech_synthesis",
        "providers": {
            "gemini_audio": {
                "available": gemini_configured,
                "model": settings.GEMINI_AUDIO_MODEL,
            },
            "openai_whisper": {
                "available": openai_configured,
                "model": "whisper-1",
            },
            "browser_web_speech": {
                "available": True,
                "description": "Zero-latency native browser SpeechRecognition & SpeechSynthesis.",
            },
        },
    }


def _sanitize_voice_err(exc: Exception) -> str:
    raw = str(exc)
    cleaned = re.sub(r"AIza[0-9A-Za-z-_]{35}", "[REDACTED]", raw)
    cleaned = re.sub(r"sk-[0-9A-Za-z-_]{20,}", "[REDACTED]", cleaned)
    cleaned = re.sub(r"key=[^&\s]+", "key=[REDACTED]", cleaned)
    low = cleaned.lower()
    if "429" in low or "resource_exhausted" in low or "quota" in low:
        return "quota/rate limit reached (429)"
    if "401" in low or "403" in low or "api_key_invalid" in low or "expired" in low:
        return "authentication/API key invalid (401)"
    return f"{type(exc).__name__}"


def _transcribe_with_gemini(
    audio_bytes: bytes,
    mime_type: str,
    language: str,
    context_hint: Optional[str],
) -> Dict[str, Any]:
    from google.genai import types
    from models.ai_provider import get_pooled_genai_client

    client = get_pooled_genai_client(settings.GEMINI_API_KEY)
    hint_line = ""
    if context_hint and context_hint.strip():
        clean_hint = " ".join(context_hint.strip().split())[:200]
        hint_line = f"\nAcademic subject/context hint for technical spelling: {clean_hint}"

    prompt = (
        f"Transcribe the spoken audio accurately into clean plain text (primary language code: {language}).\n"
        "Return ONLY the verbatim spoken words without timestamps, speaker labels, explanations, or markdown formatting.\n"
        "If the recording contains only silence, background noise, or no intelligible speech, output ONLY [NO_SPEECH]."
        f"{hint_line}"
    )

    candidate_models = list(
        dict.fromkeys(
            m for m in [settings.GEMINI_AUDIO_MODEL, *settings.GEMINI_FALLBACK_MODELS] if m
        )
    )
    last_exc: Optional[Exception] = None
    audio_part = types.Part.from_bytes(data=audio_bytes, mime_type=mime_type)

    for model_name in candidate_models:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=[prompt, audio_part],
            )
            transcript = (getattr(response, "text", None) or "").strip()
            if (
                transcript.upper() in {"[NO_SPEECH]", "NO_SPEECH", "EMPTY", "[EMPTY]", "[SILENCE]"}
                or re.fullmatch(r"[\[\(]?\d{1,2}:\d{2}(:\d{2})?(\.\d+)?[\]\)]?", transcript)
            ):
                transcript = ""
            return {
                "transcript": transcript,
                "provider": "gemini",
                "model": model_name,
                "mime_type": mime_type,
                "language": language,
                "bytes_processed": len(audio_bytes),
            }
        except Exception as exc:
            last_exc = exc
            logger.warning(f"Gemini audio model '{model_name}' failed: {_sanitize_voice_err(exc)}")
            # Do not burn fallback quota on bad auth key
            low = str(exc).lower()
            if "api_key_invalid" in low or "401" in low or "unauthenticated" in low:
                raise
            continue

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("No Gemini audio models available.")


def _transcribe_with_openai(
    audio_bytes: bytes,
    filename: str,
    mime_type: str,
    language: str,
) -> Dict[str, Any]:
    from openai import OpenAI

    client = OpenAI(api_key=settings.OPENAI_API_KEY)
    safe_ext = Path(filename or "recording.webm").suffix or ".webm"
    audio_buf = io.BytesIO(audio_bytes)
    audio_buf.name = f"voice_input{safe_ext}"

    resp = client.audio.transcriptions.create(
        model="whisper-1",
        file=audio_buf,
        language=(language or "en")[:2],
    )
    transcript = (getattr(resp, "text", None) or "").strip()
    return {
        "transcript": transcript,
        "provider": "openai",
        "model": "whisper-1",
        "mime_type": mime_type,
        "language": language,
        "bytes_processed": len(audio_bytes),
    }


def transcribe_audio_bytes(
    audio_bytes: bytes,
    filename: str = "recording.webm",
    content_type: Optional[str] = None,
    language: str = "en",
    context_hint: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Transcribes audio bytes using Gemini Multimodal Audio (primary) or OpenAI Whisper (fallback).
    """
    if not audio_bytes:
        raise ValueError("Uploaded audio recording is empty.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise ValueError(
            f"Audio recording exceeds maximum size of {MAX_AUDIO_BYTES // (1024 * 1024)} MB."
        )

    mime_type = resolve_audio_mime(filename, content_type)
    settings.reload()

    errors = []

    if settings.GEMINI_API_KEY:
        try:
            return _transcribe_with_gemini(audio_bytes, mime_type, language, context_hint)
        except Exception as e:
            reason = _sanitize_voice_err(e)
            logger.warning(f"Gemini audio transcription failed: {reason}")
            errors.append(f"Gemini audio ({reason})")

    if settings.OPENAI_API_KEY:
        try:
            return _transcribe_with_openai(audio_bytes, filename, mime_type, language)
        except Exception as e:
            reason = _sanitize_voice_err(e)
            logger.warning(f"OpenAI Whisper transcription failed: {reason}")
            errors.append(f"OpenAI Whisper ({reason})")

    if not settings.GEMINI_API_KEY and not settings.OPENAI_API_KEY:
        raise RuntimeError(
            "No cloud speech-to-text API key configured. Switch to Browser Live Voice or configure GEMINI_API_KEY in Settings."
        )

    raise RuntimeError(f"Audio transcription failed: {'; '.join(errors)}")
