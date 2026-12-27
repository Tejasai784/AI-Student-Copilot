"""Shared LLM client: Gemini primary, Grok fallback, offline-safe."""
from __future__ import annotations

from typing import Optional, Tuple, Dict, Any

from backend.config import settings
from backend.logging_config import logger
from models.ai_provider import (
    get_ai_provider,
    GeminiProvider,
    GrokProvider,
    OpenAIProvider,
    OfflineMockProvider,
    AIProviderManager
)


def llm_available() -> bool:
    settings.reload()
    provider = get_ai_provider()
    return not isinstance(provider, OfflineMockProvider) and provider.is_available()


def configured_providers() -> dict:
    settings.reload()
    gemini = GeminiProvider()
    grok = GrokProvider()
    openai_p = OpenAIProvider()
    active_prov = get_ai_provider()
    return {
        "gemini": gemini.is_available(),
        "grok": grok.is_available(),
        "openai": openai_p.is_available(),
        "offline": True,
        "gemini_model": settings.GEMINI_MODEL,
        "grok_model": settings.GROK_MODEL,
        "openai_model": settings.OPENAI_MODEL,
        "embedding_model": settings.EMBEDDING_MODEL,
        "preferred": settings.PREFERRED_PROVIDER,
        "active": active_prov.get_model_name(),
    }


def get_gemini_diagnostics() -> Dict[str, str]:
    """
    Returns diagnostic status formatted for Requirement 9:
      Gemini configured: YES/NO
      Gemini connection: SUCCESS/FAILED
      Active provider: Gemini/Offline
      Active model: <model name>

    NEVER displays the API key value.
    """
    settings.reload()
    gemini = GeminiProvider()
    configured = "YES" if gemini.is_available() else "NO"

    if configured == "YES":
        success, detail = gemini.test_connection()
        connection = "SUCCESS" if success else "FAILED"
        active_prov = "Gemini" if success else "Offline"
        active_model = gemini.model if success else "Offline Academic Fallback"
    else:
        connection = "FAILED"
        active_prov = "Offline"
        active_model = "Offline Academic Fallback"
        detail = "Add GEMINI_API_KEY or GOOGLE_API_KEY to your .env file."

    return {
        "gemini_configured": configured,
        "gemini_connection": connection,
        "active_provider": active_prov,
        "active_model": active_model,
        "detail": detail,
    }


def resolve_user_provider(preferred: Optional[str]) -> Optional[str]:
    """Returns explicit provider ('gemini' | 'grok' | 'openai') or None to use server default."""
    val = (preferred or "").strip().lower()
    return val if val in {"gemini", "grok", "openai"} else None


def get_user_preferred_provider(db: Any, user_id: int, explicit: Optional[str] = None) -> Optional[str]:
    """Resolves per-request or persisted per-user AI provider choice ('gemini' | 'grok' | 'openai' | None)."""
    direct = resolve_user_provider(explicit)
    if direct:
        return direct
    if explicit and explicit.strip().lower() == "auto":
        return None
    try:
        from database.academic_crud import get_student_settings
        stg = get_student_settings(db, user_id=user_id)
        if stg:
            return resolve_user_provider(stg.preferred_provider)
    except Exception:
        return None
    return None


def call_llm(
    prompt: str,
    system_instruction: str = "",
    preferred: Optional[str] = None,
    allow_offline: bool = True,
    max_tokens: int = 2000,
    temperature: float = 0.3,
) -> Tuple[str, str]:
    """
    Returns (text, model_label) using AIProviderManager with automatic fallback resilience.
    """
    settings.reload()
    order = (preferred or settings.PREFERRED_PROVIDER or "auto").strip().lower()

    if order == "offline":
        mock = OfflineMockProvider()
        return (
            mock.generate_text(
                prompt,
                system_instruction=system_instruction,
                temperature=temperature,
                max_tokens=max_tokens,
            ),
            mock.get_model_name(),
        )

    manager = AIProviderManager()
    text, provider_name, model_name, is_fb = manager.generate_text_with_resilience(
        prompt=prompt,
        system_instruction=system_instruction,
        temperature=temperature,
        max_tokens=max_tokens,
        preferred=order,
    )

    if not allow_offline and provider_name == "Offline":
        raise RuntimeError("No LLM API key configured and offline fallback disabled.")

    return text, model_name
