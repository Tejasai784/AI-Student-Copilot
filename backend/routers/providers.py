"""AI provider health, configuration, and diagnostics router."""
from __future__ import annotations

from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.config import settings, update_env_file
from backend.deps import get_db_session, get_optional_current_user
from backend.schemas import ApiResponse, ProviderDiagnosticsResponse
from database.models import User
from services.llm_client import (
    configured_providers,
    get_gemini_diagnostics,
    llm_available,
)
from models.ai_provider import GeminiProvider, OpenAIProvider, get_ai_provider

router = APIRouter(prefix="/api/v1/providers", tags=["AI Providers"])


@router.get("/diagnostics", response_model=ApiResponse[Dict[str, Any]])
def get_provider_diagnostics(user: Optional[User] = Depends(get_optional_current_user)):
    """Returns safe diagnostics for active AI models and connections (Requirement 9 & Amendments 1-2).

    Never displays or leaks raw API keys.
    """
    settings.reload()
    diag = get_gemini_diagnostics()

    # OpenAI optional status (Amendment 2)
    openai_key_configured = bool(settings.OPENAI_API_KEY and settings.OPENAI_API_KEY.strip())
    openai_connection = "NOT CONFIGURED"
    if openai_key_configured:
        try:
            op = OpenAIProvider()
            ok, _ = op.test_connection()
            openai_connection = "SUCCESS" if ok else "FAILED"
        except Exception:
            openai_connection = "FAILED"

    result = {
        "gemini_configured": diag.get("gemini_configured", "NO") == "YES",
        "gemini_connection": diag.get("gemini_connection", "FAILED"),
        "active_provider": diag.get("active_provider", "Offline"),
        "active_model": diag.get("active_model", settings.GEMINI_MODEL),
        "detail": diag.get("detail", ""),
        "fallback_models": settings.GEMINI_FALLBACK_MODELS,
        "openai_configured": openai_key_configured,
        "openai_connection": openai_connection,
        "openai_model": settings.OPENAI_MODEL,
        "preferred_provider": settings.PREFERRED_PROVIDER,
    }
    return ApiResponse(success=True, data=result)


@router.post("/test", response_model=ApiResponse[Dict[str, Any]])
def test_provider_connection(user: Optional[User] = Depends(get_optional_current_user)):
    """Runs a minimal live connectivity test on the active provider and refreshes telemetry cache."""
    from models.ai_provider import AIProviderManager
    settings.reload()
    mgr = AIProviderManager()
    mgr.invalidate_telemetry_cache()
    provider = get_ai_provider()
    success, detail = provider.test_connection()
    return ApiResponse(
        success=success,
        data={
            "provider_name": provider.get_model_name(),
            "connected": success,
            "detail": detail,
            "telemetry": mgr.get_telemetry(force_refresh=True),
        },
        message="Connection verified." if success else "Connection test failed."
    )


class ProviderConfigureRequest(BaseModel):
    gemini_api_key: Optional[str] = None
    gemini_model: Optional[str] = None
    openai_api_key: Optional[str] = None
    preferred_provider: Optional[str] = None


@router.post("/configure", response_model=ApiResponse[Dict[str, Any]])
def configure_provider_keys(
    req: ProviderConfigureRequest,
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Updates provider keys/models in local .env safely without ever echoing secret values."""
    from models.ai_provider import AIProviderManager
    updates: Dict[str, str] = {}
    if req.gemini_api_key is not None:
        cleaned = req.gemini_api_key.strip()
        if cleaned:
            updates["GEMINI_API_KEY"] = cleaned
            updates["GOOGLE_API_KEY"] = cleaned
    if req.gemini_model is not None and req.gemini_model.strip():
        updates["GEMINI_MODEL"] = req.gemini_model.strip()
    if req.openai_api_key is not None:
        updates["OPENAI_API_KEY"] = req.openai_api_key.strip()
    if req.preferred_provider is not None and req.preferred_provider.strip():
        updates["PREFERRED_PROVIDER"] = req.preferred_provider.strip().lower()

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No configuration changes supplied.",
        )

    update_env_file(updates)
    mgr = AIProviderManager()
    mgr.gemini_circuit.reset()
    mgr.openai_circuit.reset()
    mgr.invalidate_telemetry_cache()
    telemetry = mgr.get_telemetry(force_refresh=True)
    return ApiResponse(
        success=telemetry["gemini"]["connection"] == "SUCCESS",
        data=telemetry,
        message=(
            "Gemini API connected successfully."
            if telemetry["gemini"]["connection"] == "SUCCESS"
            else f"Configuration saved. Status: {telemetry['gemini']['detail']}"
        ),
    )


@router.get("", response_model=ApiResponse[Dict[str, Any]])
def get_active_provider_info(user: Optional[User] = Depends(get_optional_current_user)):
    """Lists configured providers and active models."""
    provs = configured_providers()
    return ApiResponse(success=True, data=provs)


@router.get("/telemetry", response_model=ApiResponse[Dict[str, Any]])
def get_provider_telemetry(
    refresh: bool = Query(False),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Returns real-time provider circuit breaker states and latency metrics."""
    from models.ai_provider import AIProviderManager
    mgr = AIProviderManager()
    data = mgr.get_telemetry(force_refresh=refresh)
    return ApiResponse(success=True, data=data)
