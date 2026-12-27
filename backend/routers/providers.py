"""AI provider health, configuration, and diagnostics router."""
from __future__ import annotations

from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.config import settings, update_env_file
from backend.deps import get_db_session, get_optional_current_user, require_admin_user
from backend.schemas import ApiResponse, ProviderDiagnosticsResponse
from database.models import User
from services.llm_client import (
    configured_providers,
    get_gemini_diagnostics,
    llm_available,
)
from models.ai_provider import GeminiProvider, GrokProvider, OpenAIProvider, get_ai_provider

router = APIRouter(prefix="/api/v1/providers", tags=["AI Providers"])


@router.get("/diagnostics", response_model=ApiResponse[Dict[str, Any]])
def get_provider_diagnostics(admin_user: User = Depends(require_admin_user)):
    """Returns safe diagnostics for active AI models and connections (Requirement 9 & Amendments 1-2).

    Never displays or leaks raw API keys.
    """
    settings.reload()
    diag = get_gemini_diagnostics()

    # Grok optional fallback status (xAI)
    grok_key_configured = bool(settings.GROK_API_KEY and settings.GROK_API_KEY.strip())
    grok_connection = "NOT CONFIGURED"
    if grok_key_configured:
        try:
            gp = GrokProvider()
            ok, _ = gp.test_connection()
            grok_connection = "SUCCESS" if ok else "FAILED"
        except Exception:
            grok_connection = "FAILED"

    # OpenAI optional legacy status
    openai_key_configured = bool(settings.OPENAI_API_KEY and settings.OPENAI_API_KEY.strip())
    openai_connection = "NOT CONFIGURED"
    if openai_key_configured:
        try:
            op = OpenAIProvider()
            ok, _ = op.test_connection()
            openai_connection = "SUCCESS" if ok else "FAILED"
        except Exception:
            openai_connection = "FAILED"

    preferred = settings.PREFERRED_PROVIDER
    active_prov = diag.get("active_provider", "Offline")
    active_model = diag.get("active_model", settings.GEMINI_MODEL)
    detail = diag.get("detail", "")
    if preferred == "grok" and grok_connection == "SUCCESS":
        active_prov = "Grok"
        active_model = settings.GROK_MODEL
        detail = "Grok API connected successfully (primary provider)."
    elif preferred == "openai" and openai_connection == "SUCCESS":
        active_prov = "OpenAI"
        active_model = settings.OPENAI_MODEL
        detail = "OpenAI API connected successfully (primary provider)."
    elif active_prov == "Offline" and grok_connection == "SUCCESS":
        active_prov = "Grok"
        active_model = settings.GROK_MODEL
        detail = "Grok API connected successfully (fallback provider)."
    elif preferred == "auto" and active_prov == "Offline" and openai_connection == "SUCCESS":
        active_prov = "OpenAI"
        active_model = settings.OPENAI_MODEL
        detail = "OpenAI API connected successfully."

    result = {
        "gemini_configured": diag.get("gemini_configured", "NO") == "YES",
        "gemini_connection": diag.get("gemini_connection", "FAILED"),
        "active_provider": active_prov,
        "active_model": active_model,
        "detail": detail,
        "fallback_models": settings.GEMINI_FALLBACK_MODELS,
        "grok_configured": grok_key_configured,
        "grok_connection": grok_connection,
        "grok_model": settings.GROK_MODEL,
        "openai_configured": openai_key_configured,
        "openai_connection": openai_connection,
        "openai_model": settings.OPENAI_MODEL,
        "preferred_provider": preferred,
    }
    return ApiResponse(success=True, data=result)


@router.post("/test", response_model=ApiResponse[Dict[str, Any]])
def test_provider_connection(admin_user: User = Depends(require_admin_user)):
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
    grok_api_key: Optional[str] = None
    grok_model: Optional[str] = None
    openai_api_key: Optional[str] = None
    openai_model: Optional[str] = None
    preferred_provider: Optional[str] = None


@router.post("/configure", response_model=ApiResponse[Dict[str, Any]])
def configure_provider_keys(
    req: ProviderConfigureRequest,
    admin_user: User = Depends(require_admin_user),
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
    if req.grok_api_key is not None:
        cleaned_g = req.grok_api_key.strip()
        updates["XAI_API_KEY"] = cleaned_g
        updates["GROK_API_KEY"] = cleaned_g
    if req.grok_model is not None and req.grok_model.strip():
        updates["GROK_MODEL"] = req.grok_model.strip()
    if req.openai_api_key is not None:
        updates["OPENAI_API_KEY"] = req.openai_api_key.strip()
    if req.openai_model is not None and req.openai_model.strip():
        updates["OPENAI_MODEL"] = req.openai_model.strip()
    if req.preferred_provider is not None and req.preferred_provider.strip():
        pref = req.preferred_provider.strip().lower()
        if pref not in {"auto", "gemini", "grok", "openai", "offline"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="preferred_provider must be one of: auto, gemini, grok, openai, offline.",
            )
        updates["PREFERRED_PROVIDER"] = pref
        updates["AI_PROVIDER"] = pref

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No configuration changes supplied.",
        )

    update_env_file(updates)
    mgr = AIProviderManager()
    mgr.gemini_circuit.reset()
    mgr.grok_circuit.reset()
    mgr.openai_circuit.reset()
    mgr.invalidate_telemetry_cache()
    telemetry = mgr.get_telemetry(force_refresh=True)
    pref_now = telemetry.get("preferred_provider", "gemini")
    gemini_ok = (telemetry.get("gemini") or {}).get("connection") == "SUCCESS"
    grok_ok = (telemetry.get("grok") or {}).get("connection") == "SUCCESS"
    openai_ok = (telemetry.get("openai") or {}).get("connection") == "SUCCESS"
    if pref_now == "grok":
        ok = grok_ok
        msg = (
            "Grok API connected successfully (set as primary)."
            if grok_ok
            else f"Configuration saved. Grok status: {(telemetry.get('grok') or {}).get('detail', 'Not configured')}"
        )
    elif pref_now == "openai":
        ok = openai_ok
        msg = (
            "OpenAI API connected successfully (set as primary)."
            if openai_ok
            else f"Configuration saved. OpenAI status: {(telemetry.get('openai') or {}).get('detail', 'Not configured')}"
        )
    elif pref_now == "gemini":
        ok = gemini_ok
        msg = (
            "Gemini API connected successfully (set as primary)."
            if gemini_ok
            else f"Configuration saved. Gemini status: {(telemetry.get('gemini') or {}).get('detail', 'Not configured')}"
        )
    else:
        ok = gemini_ok or grok_ok or openai_ok
        msg = (
            f"Provider connected successfully ({telemetry.get('active_provider', 'Offline')})."
            if ok
            else f"Configuration saved. Status: {(telemetry.get('gemini') or {}).get('detail', 'Not configured')}"
        )
    return ApiResponse(
        success=ok,
        data=telemetry,
        message=msg,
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
