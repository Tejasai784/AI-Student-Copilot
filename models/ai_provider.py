"""AI Model Provider Abstraction with Model-Level Fallback & Resiliency.
Complies with V2.0 Specification & Amendments 1-3:
- Amendment 1: Gemini Primary -> Alternate Gemini Models (GEMINI_FALLBACK_MODELS) -> OpenAI -> Offline
- Amendment 2: Optional OpenAI provider (graceful skip if key omitted)
- Amendment 3: In-memory circuit breaker & health tracking (no over-engineering)
"""
from __future__ import annotations

import abc
import base64
import hashlib
import json
import os
import re
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional, Tuple, Dict, Any, List, Generator

from backend.config import settings
from backend.logging_config import logger


@dataclass
class ProviderToolCall:
    """Normalized structured function-call emitted by an AI provider."""
    call_id: str
    name: str
    arguments: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolTurnResult:
    """Result of one LLM turn that may contain text and/or structured tool calls."""
    text: str = ""
    tool_calls: List[ProviderToolCall] = field(default_factory=list)
    model: str = ""
    provider: str = ""
    response_id: Optional[str] = None
    raw_assistant_parts: Any = None
    finish_reason: str = "stop"


def _sanitize_tool_schema(schema: Dict[str, Any]) -> Dict[str, Any]:
    """Converts Pydantic JSON schemas into a clean subset compatible with both Gemini and OpenAI."""
    if not isinstance(schema, dict):
        return {"type": "object", "properties": {}}

    defs = schema.get("$defs") or schema.get("definitions") or {}

    def _clean(node: Any) -> Any:
        if not isinstance(node, dict):
            return node

        # Inline local $ref if present
        if "$ref" in node and isinstance(node["$ref"], str):
            ref_name = node["$ref"].rsplit("/", 1)[-1]
            target = defs.get(ref_name)
            if isinstance(target, dict):
                merged = dict(target)
                for k, v in node.items():
                    if k != "$ref":
                        merged.setdefault(k, v)
                node = merged

        # Collapse Optional[...] encoded as anyOf: [T, {"type": "null"}]
        if "anyOf" in node and isinstance(node["anyOf"], list):
            non_null = [
                opt for opt in node["anyOf"]
                if not (isinstance(opt, dict) and opt.get("type") == "null")
            ]
            if non_null:
                chosen = dict(non_null[0]) if isinstance(non_null[0], dict) else {}
                if "description" in node and "description" not in chosen:
                    chosen["description"] = node["description"]
                if "default" in node and "default" not in chosen:
                    chosen["default"] = node["default"]
                node = chosen

        out: Dict[str, Any] = {}
        allowed_keys = {
            "type", "description", "enum", "items", "properties",
            "required", "minimum", "maximum", "minLength", "maxLength",
            "default", "format",
        }
        for k, v in node.items():
            if k not in allowed_keys:
                continue
            if k == "properties" and isinstance(v, dict):
                out["properties"] = {pk: _clean(pv) for pk, pv in v.items()}
            elif k == "items":
                out["items"] = _clean(v)
            else:
                out[k] = v

        if out.get("type") == "object" and "properties" not in out:
            out["properties"] = {}
        return out

    cleaned = _clean(schema)
    if not isinstance(cleaned, dict) or not cleaned.get("type"):
        cleaned = {"type": "object", "properties": cleaned.get("properties", {}) if isinstance(cleaned, dict) else {}}
    return cleaned


# ============================================================================
# Keep-Alive SDK Client Pools (eliminate repeated TCP/TLS handshakes)
# ============================================================================

_GENAI_CLIENTS: Dict[Tuple[str, int], Any] = {}
_GENAI_CLIENTS_LOCK = threading.Lock()
_OPENAI_CLIENTS: Dict[str, Any] = {}
_OPENAI_CLIENTS_LOCK = threading.Lock()
_MODEL_COOLDOWN_UNTIL: Dict[Tuple[str, str], float] = {}
_MODEL_COOLDOWN_LOCK = threading.Lock()
_SEARCH_GROUNDING_COOLDOWN_UNTIL: Dict[Tuple[str, str], float] = {}
_SEARCH_GROUNDING_COOLDOWN_LOCK = threading.Lock()


def _is_google_search_grounding_allowed(api_key: str) -> bool:
    """Skips Gemini GoogleSearch tool temporarily if the key returned 429/403/quota for grounding."""
    test_scope = os.getenv("PYTEST_CURRENT_TEST", "")
    key_sig = hashlib.sha256((api_key or "").encode("utf-8")).hexdigest()[:10]
    with _SEARCH_GROUNDING_COOLDOWN_LOCK:
        until = _SEARCH_GROUNDING_COOLDOWN_UNTIL.get((test_scope, key_sig), 0.0)
        return time.time() >= until


def _mark_google_search_grounding_cooldown(api_key: str, seconds: float = 600.0) -> None:
    test_scope = os.getenv("PYTEST_CURRENT_TEST", "")
    key_sig = hashlib.sha256((api_key or "").encode("utf-8")).hexdigest()[:10]
    with _SEARCH_GROUNDING_COOLDOWN_LOCK:
        _SEARCH_GROUNDING_COOLDOWN_UNTIL[(test_scope, key_sig)] = time.time() + seconds


def _should_disable_search_tool_on_error(err_lower: str) -> bool:
    """Detects errors caused by GoogleSearch grounding being unsupported or 0-quota on free tier."""
    return any(
        tok in err_lower
        for tok in (
            "invalid_argument",
            "400",
            "google_search",
            "resource_exhausted",
            "resourceexhausted",
            "429",
            "quota",
            "billing",
            "permission_denied",
            "403",
        )
    ) or ("search" in err_lower and "not supported" in err_lower)


def _order_models_with_cooldown(models: List[str]) -> List[str]:
    """Moves models currently in 503/504 cooldown to the back so active models answer fast."""
    test_scope = os.getenv("PYTEST_CURRENT_TEST", "")
    now = time.time()
    healthy: List[str] = []
    cooling: List[str] = []
    with _MODEL_COOLDOWN_LOCK:
        for m in models:
            until = _MODEL_COOLDOWN_UNTIL.get((test_scope, m), 0.0)
            if until > now:
                cooling.append(m)
            else:
                healthy.append(m)
    return healthy + cooling if healthy else models


def _mark_model_cooldown(model_name: str, seconds: float = 120.0) -> None:
    test_scope = os.getenv("PYTEST_CURRENT_TEST", "")
    with _MODEL_COOLDOWN_LOCK:
        _MODEL_COOLDOWN_UNTIL[(test_scope, model_name)] = time.time() + seconds


def _extract_gemini_grounding_sources(response: Any) -> List[Dict[str, Any]]:
    """Extracts clickable web source citations from Gemini Google Search grounding metadata."""
    try:
        from tools.web_research import is_safe_public_url, extract_domain
    except Exception:
        return []

    sources: List[Dict[str, Any]] = []
    seen_urls = set()

    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        gm = getattr(cand, "grounding_metadata", None)
        if not gm:
            continue
        chunks = getattr(gm, "grounding_chunks", None) or []
        supports = getattr(gm, "grounding_supports", None) or []

        chunk_excerpts: Dict[int, str] = {}
        for sup in supports:
            seg = getattr(sup, "segment", None)
            seg_text = (getattr(seg, "text", None) or "").strip() if seg else ""
            indices = getattr(sup, "grounding_chunk_indices", None) or []
            if seg_text:
                for c_idx in indices:
                    if c_idx not in chunk_excerpts:
                        chunk_excerpts[c_idx] = seg_text[:320]

        for idx, ch in enumerate(chunks):
            web = getattr(ch, "web", None)
            if not web:
                continue
            url = (getattr(web, "uri", None) or "").strip()
            if not url or url in seen_urls or not is_safe_public_url(url):
                continue
            seen_urls.add(url)
            title = (getattr(web, "title", None) or "").strip() or extract_domain(url) or "Google Search Result"
            domain = extract_domain(title if "." in title and " " not in title else url) or extract_domain(url)
            excerpt = chunk_excerpts.get(idx) or f"Verified via Google Search grounding ({domain or 'web'})."
            sources.append({
                "source_type": "web",
                "title": title,
                "document_name": title,
                "filename": domain or title,
                "url": url,
                "domain": domain,
                "page_number": 1,
                "excerpt": excerpt,
                "chunk_index": len(sources),
            })

    return sources


def get_pooled_genai_client(api_key: str, timeout_ms: int = 15000):
    """Returns a reusable keep-alive google.genai.Client per API key + timeout.

    Bypassed when google.genai.Client is mocked so unit tests observe every call cleanly.
    Sets an explicit HTTP deadline so stalled models fail over quickly instead of hanging ~60s.
    """
    from google import genai
    from google.genai import types

    if not isinstance(genai.Client, type):
        return genai.Client(api_key=api_key)

    http_opts = types.HttpOptions(timeout=timeout_ms)
    if os.getenv("PYTEST_CURRENT_TEST"):
        return genai.Client(api_key=api_key, http_options=http_opts)

    cache_key = (api_key, timeout_ms)
    with _GENAI_CLIENTS_LOCK:
        client = _GENAI_CLIENTS.get(cache_key)
        if client is None:
            if len(_GENAI_CLIENTS) >= 8:
                _GENAI_CLIENTS.clear()
            client = genai.Client(api_key=api_key, http_options=http_opts)
            _GENAI_CLIENTS[cache_key] = client
        return client


def get_pooled_openai_client(api_key: str, timeout: float = 15.0, base_url: Optional[str] = None):
    """Returns a reusable keep-alive OpenAI-compatible client per API key + base_url + timeout."""
    from openai import OpenAI

    if os.getenv("PYTEST_CURRENT_TEST") or not isinstance(OpenAI, type):
        return OpenAI(api_key=api_key, base_url=base_url) if base_url else OpenAI(api_key=api_key)

    cache_key = f"{api_key}:{base_url or 'default'}:{timeout}"
    with _OPENAI_CLIENTS_LOCK:
        client = _OPENAI_CLIENTS.get(cache_key)
        if client is None:
            if len(_OPENAI_CLIENTS) >= 8:
                _OPENAI_CLIENTS.clear()
            client = (
                OpenAI(api_key=api_key, base_url=base_url, timeout=timeout)
                if base_url
                else OpenAI(api_key=api_key, timeout=timeout)
            )
            _OPENAI_CLIENTS[cache_key] = client
        return client


# ============================================================================
# Base Interface
# ============================================================================

class BaseAIProvider(abc.ABC):
    """Abstract interface for all AI/LLM providers."""

    @abc.abstractmethod
    def generate_text(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000
    ) -> str:
        """Generates completion text from prompt and system instruction."""
        pass

    @abc.abstractmethod
    def stream_text(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000
    ) -> Generator[str, None, None]:
        """Streams completion tokens from prompt."""
        pass

    @abc.abstractmethod
    def get_model_name(self) -> str:
        """Returns the identifier of the active model."""
        pass

    @abc.abstractmethod
    def is_available(self) -> bool:
        """Returns True if the provider is properly configured with credentials."""
        pass

    def test_connection(self) -> Tuple[bool, str]:
        """Performs a safe connectivity check without exposing secrets."""
        return True, "SUCCESS"


# ============================================================================
# Gemini Provider (Primary with Model Fallback — Amendment 1)
# ============================================================================

class GeminiProvider(BaseAIProvider):
    """Google Gemini API Provider using current google-genai SDK.

    Includes automatic model-level fallback (GEMINI_FALLBACK_MODELS) on capacity/503 errors.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        fallback_models: Optional[List[str]] = None
    ):
        settings.reload()
        self._explicit_key = api_key
        self._explicit_model = model
        self._explicit_fallback_models = fallback_models

    @property
    def api_key(self) -> str:
        return (
            self._explicit_key
            or os.getenv("GEMINI_API_KEY")
            or os.getenv("GOOGLE_API_KEY")
            or os.getenv("AI_API_KEY")
            or settings.GEMINI_API_KEY
            or ""
        ).strip()

    @property
    def model(self) -> str:
        return (
            self._explicit_model
            or os.getenv("GEMINI_MODEL")
            or os.getenv("AI_MODEL")
            or settings.GEMINI_MODEL
            or "gemini-3.5-flash"
        ).strip()

    @property
    def fallback_models(self) -> List[str]:
        if self._explicit_fallback_models is not None:
            return self._explicit_fallback_models
        return settings.GEMINI_FALLBACK_MODELS

    @fallback_models.setter
    def fallback_models(self, value: List[str]) -> None:
        self._explicit_fallback_models = value

    def is_available(self) -> bool:
        return bool(self.api_key)

    def get_model_name(self) -> str:
        return f"Gemini ({self.model})"

    def test_connection(self) -> Tuple[bool, str]:
        """Safe minimal connectivity test using pooled keep-alive client."""
        if not self.is_available():
            return False, "FAILED: GEMINI_API_KEY or GOOGLE_API_KEY is missing"
        try:
            client = get_pooled_genai_client(self.api_key)
            client.models.get(model=self.model)
            return True, "SUCCESS"
        except Exception as exc:
            raw_err = str(exc)
            sanitized = re.sub(r'AIza[0-9A-Za-z-_]{35}', '[REDACTED]', raw_err)
            sanitized = re.sub(r'key=[^&\s]+', 'key=[REDACTED]', sanitized)
            logger.warning(f"Gemini connection verification failed: {sanitized}")
            return False, f"FAILED: {sanitized}"

    @staticmethod
    def _build_gemini_contents(
        prompt: str,
        types_mod: Any,
        media_parts: Optional[List[Dict[str, Any]]] = None,
        conversation_turns: Optional[List[Dict[str, str]]] = None,
    ) -> Any:
        final_parts: List[Any] = [types_mod.Part.from_text(text=prompt)]
        if media_parts:
            for mp in media_parts:
                if mp.get("data") and mp.get("mime_type"):
                    final_parts.append(types_mod.Part.from_bytes(data=mp["data"], mime_type=mp["mime_type"]))

        if not conversation_turns:
            if not media_parts:
                return prompt
            return [prompt] + [
                types_mod.Part.from_bytes(data=mp["data"], mime_type=mp["mime_type"])
                for mp in media_parts
                if mp.get("data") and mp.get("mime_type")
            ]

        contents_list: List[Any] = []
        for turn in conversation_turns:
            text_val = str(turn.get("content") or "").strip()
            if not text_val:
                continue
            role = "model" if str(turn.get("role") or "").lower() in ("assistant", "model") else "user"
            contents_list.append(
                types_mod.Content(role=role, parts=[types_mod.Part.from_text(text=text_val)])
            )
        contents_list.append(types_mod.Content(role="user", parts=final_parts))
        return contents_list

    def generate_text(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        media_parts: Optional[List[Dict[str, Any]]] = None,
        enable_web_search: bool = False,
        grounding_sources_out: Optional[List[Dict[str, Any]]] = None,
        conversation_turns: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        if not self.is_available():
            raise RuntimeError("Gemini API key is not configured.")
        from google import genai
        from google.genai import types

        contents: Any = self._build_gemini_contents(
            prompt,
            types,
            media_parts=media_parts,
            conversation_turns=conversation_turns,
        )

        # Chain: primary model followed by configured fallback models (cooldown-aware)
        raw_models = [self.model]
        for fb_model in self.fallback_models:
            if fb_model and fb_model not in raw_models:
                raw_models.append(fb_model)
        models_to_try = _order_models_with_cooldown(raw_models)

        last_error = None
        for idx, current_model in enumerate(models_to_try):
            has_more_fallbacks = idx < (len(models_to_try) - 1)
            # Fail fast across fallback models instead of blocking 6s before switching;
            # only retry briefly on the final model.
            max_attempts = 1 if has_more_fallbacks else 2
            use_search_tool = bool(
                enable_web_search
                and hasattr(types, "GoogleSearch")
                and _is_google_search_grounding_allowed(self.api_key)
            )
            for attempt in range(1, max_attempts + 1):
                for _search_pass in range(2):
                    try:
                        client = get_pooled_genai_client(self.api_key)
                        config_args: Dict[str, Any] = {
                            "temperature": temperature,
                            "max_output_tokens": max_tokens,
                        }
                        if system_instruction:
                            config_args["system_instruction"] = system_instruction
                        if use_search_tool:
                            config_args["tools"] = [types.Tool(google_search=types.GoogleSearch())]

                        response = client.models.generate_content(
                            model=current_model,
                            contents=contents,
                            config=types.GenerateContentConfig(**config_args)
                        )
                        if grounding_sources_out is not None:
                            grounding_sources_out.extend(_extract_gemini_grounding_sources(response))
                        return response.text or ""
                    except Exception as exc:
                        raw_err = str(exc)
                        err_lower = raw_err.lower()
                        if use_search_tool and _should_disable_search_tool_on_error(err_lower):
                            # Free-tier keys return 429 RESOURCE_EXHAUSTED on GoogleSearch grounding even
                            # when standard generate_content works cleanly. Retry immediately on the SAME
                            # model without the tool (using retrieved web_context_block) and cool down grounding.
                            if any(tok in err_lower for tok in ("429", "resource_exhausted", "resourceexhausted", "quota", "billing", "403", "permission_denied")):
                                _mark_google_search_grounding_cooldown(self.api_key, seconds=600.0)
                            use_search_tool = False
                            logger.info(
                                f"GoogleSearch grounding unavailable on {current_model}; retrying cleanly without Search tool using retrieved web context."
                            )
                            continue
                        is_transient = any(
                            ind in err_lower
                            for ind in [
                                "503", "504", "deadline_exceeded", "deadline",
                                "unavailable", "overloaded", "temporarily unavailable",
                                "resourceexhausted", "429", "timed out", "timeout",
                            ]
                        )
                        is_auth_error = any(
                            ind in err_lower
                            for ind in ["api_key_invalid", "401", "unauthenticated", "invalid api key"]
                        )
                        if is_auth_error:
                            sanitized = re.sub(r'AIza[0-9A-Za-z-_]{35}', '[REDACTED]', raw_err)
                            sanitized = re.sub(r'key=[^&\s]+', 'key=[REDACTED]', sanitized)
                            logger.error(f"Gemini authentication error: {sanitized}")
                            raise RuntimeError(f"Gemini API error: {sanitized}") from None

                        if is_transient:
                            _mark_model_cooldown(current_model, seconds=120.0)
                        last_error = exc
                        if is_transient and attempt < max_attempts:
                            sleep_sec = 0.6
                            logger.warning(
                                f"Gemini model {current_model} transient error (attempt {attempt}/{max_attempts}): {raw_err}. "
                                f"Retrying in {sleep_sec}s..."
                            )
                            time.sleep(sleep_sec)
                        break  # Exit _search_pass to retry outer attempt or move to fallback model

            logger.warning(f"Gemini model {current_model} exhausted retries. Attempting alternate model...")

        # If all Gemini models fail
        sanitized = re.sub(r'AIza[0-9A-Za-z-_]{35}', '[REDACTED]', str(last_error or "Generation failed"))
        sanitized = re.sub(r'key=[^&\s]+', 'key=[REDACTED]', sanitized)
        logger.error(f"All configured Gemini models failed: {sanitized}")
        raise RuntimeError(f"Gemini API error: {sanitized}") from None

    def generate_with_tools(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        system_instruction: str = "",
        temperature: float = 0.2,
        max_tokens: int = 2200,
    ) -> ToolTurnResult:
        """Calls Gemini with structured FunctionDeclaration definitions and returns ToolTurnResult."""
        if not self.is_available():
            raise ValueError("Gemini API key is not configured.")

        from google.genai import types

        declarations = [
            types.FunctionDeclaration(
                name=t["name"],
                description=t.get("description", ""),
                parameters_json_schema=_sanitize_tool_schema(
                    t.get("parameters") or {"type": "object", "properties": {}}
                ),
            )
            for t in (tools or [])
        ]
        gemini_tools = [types.Tool(function_declarations=declarations)] if declarations else None

        contents: List[Any] = []
        pending_fn_responses: List[Any] = []

        def _flush_fn_responses() -> None:
            if pending_fn_responses:
                contents.append(types.Content(role="user", parts=list(pending_fn_responses)))
                pending_fn_responses.clear()

        for msg in messages:
            role = msg.get("role", "user")
            if role == "tool":
                raw_res = msg.get("result")
                if isinstance(raw_res, dict):
                    resp_dict = raw_res
                else:
                    resp_dict = {"result": raw_res}
                pending_fn_responses.append(
                    types.Part.from_function_response(
                        name=str(msg.get("name", "")),
                        response=resp_dict,
                    )
                )
                continue

            _flush_fn_responses()

            if role == "assistant":
                raw_parts = msg.get("raw_parts")
                if isinstance(raw_parts, list) and raw_parts:
                    contents.append(types.Content(role="model", parts=raw_parts))
                else:
                    parts: List[Any] = []
                    if msg.get("content"):
                        parts.append(types.Part.from_text(text=str(msg["content"])))
                    for tc in msg.get("tool_calls", []):
                        parts.append(
                            types.Part.from_function_call(
                                name=str(tc.get("name", "")),
                                args=dict(tc.get("arguments") or {}),
                            )
                        )
                    if parts:
                        contents.append(types.Content(role="model", parts=parts))
            else:
                parts = []
                text_body = str(msg.get("content") or "")
                if text_body:
                    parts.append(types.Part.from_text(text=text_body))
                for mp in (msg.get("media_parts") or []):
                    raw = mp.get("bytes")
                    if raw:
                        parts.append(
                            types.Part.from_bytes(
                                data=raw,
                                mime_type=mp.get("mime_type", "application/octet-stream"),
                            )
                        )
                if parts:
                    contents.append(types.Content(role="user", parts=parts))

        _flush_fn_responses()

        models_to_try = _order_models_with_cooldown(
            [self.model] + [m for m in self.fallback_models if m != self.model]
        )
        last_error: Optional[Exception] = None
        client = get_pooled_genai_client(self.api_key, timeout_ms=25000)

        for target_model in models_to_try:
            for attempt in range(2):
                try:
                    config = types.GenerateContentConfig(
                        temperature=temperature,
                        max_output_tokens=max_tokens,
                        system_instruction=system_instruction if system_instruction else None,
                        tools=gemini_tools,
                    )
                    response = client.models.generate_content(
                        model=target_model,
                        contents=contents,
                        config=config,
                    )

                    extracted_parts: List[Any] = []
                    text_chunks: List[str] = []
                    calls: List[ProviderToolCall] = []

                    candidates = getattr(response, "candidates", None) or []
                    if candidates and getattr(candidates[0], "content", None):
                        extracted_parts = list(getattr(candidates[0].content, "parts", None) or [])
                        for idx, part in enumerate(extracted_parts):
                            fc = getattr(part, "function_call", None)
                            if fc is not None and getattr(fc, "name", None):
                                raw_args = getattr(fc, "args", None) or {}
                                try:
                                    args_dict = dict(raw_args)
                                except Exception:
                                    args_dict = {}
                                call_id = getattr(fc, "id", None) or f"gemini_{target_model}_{idx}_{int(time.time()*1000)}"
                                calls.append(
                                    ProviderToolCall(
                                        call_id=str(call_id),
                                        name=str(fc.name),
                                        arguments=args_dict,
                                    )
                                )
                            elif getattr(part, "text", None) and not getattr(part, "thought", False):
                                text_chunks.append(str(part.text))
                    elif getattr(response, "function_calls", None):
                        for idx, fc in enumerate(response.function_calls):
                            calls.append(
                                ProviderToolCall(
                                    call_id=str(getattr(fc, "id", None) or f"gemini_fc_{idx}"),
                                    name=str(fc.name),
                                    arguments=dict(getattr(fc, "args", None) or {}),
                                )
                            )
                    elif getattr(response, "text", None):
                        text_chunks.append(str(response.text))

                    return ToolTurnResult(
                        text="".join(text_chunks).strip(),
                        tool_calls=calls,
                        model=target_model,
                        provider="gemini",
                        raw_assistant_parts=extracted_parts or None,
                        finish_reason="tool_calls" if calls else "stop",
                    )
                except Exception as exc:
                    last_error = exc
                    err_str = str(exc).upper()
                    is_503 = any(c in err_str for c in ["503", "504", "UNAVAILABLE", "HIGH DEMAND"])
                    is_rate = "429" in err_str or "RESOURCE_EXHAUSTED" in err_str
                    if is_503:
                        _mark_model_cooldown(target_model, seconds=120.0)
                        break
                    if is_rate and attempt == 0:
                        time.sleep(0.5)
                        continue
                    break

        sanitized = re.sub(r'AIza[0-9A-Za-z-_]{35}', '[REDACTED]', str(last_error or "Tool turn failed"))
        sanitized = re.sub(r'key=[^&\s]+', 'key=[REDACTED]', sanitized)
        raise RuntimeError(f"Gemini tool-calling error: {sanitized}") from None

    def stream_text(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        media_parts: Optional[List[Dict[str, Any]]] = None,
        enable_web_search: bool = False,
        on_web_sources: Optional[Any] = None,
        conversation_turns: Optional[List[Dict[str, str]]] = None,
    ) -> Generator[str, None, None]:
        """Streams completion tokens (with optional multimodal parts, multi-turn history & Google Search grounding)."""
        if not self.is_available():
            raise RuntimeError("Gemini API key is not configured.")
        from google import genai
        from google.genai import types

        contents: Any = self._build_gemini_contents(
            prompt,
            types,
            media_parts=media_parts,
            conversation_turns=conversation_turns,
        )

        raw_models = [self.model]
        for fb_model in self.fallback_models:
            if fb_model and fb_model not in raw_models:
                raw_models.append(fb_model)
        models_to_try = _order_models_with_cooldown(raw_models)
        client = get_pooled_genai_client(self.api_key)
        for current_model in models_to_try:
            use_search_tool = bool(
                enable_web_search
                and hasattr(types, "GoogleSearch")
                and _is_google_search_grounding_allowed(self.api_key)
            )
            for _search_pass in range(2):
                emitted_any = False
                collected_grounding: List[Dict[str, Any]] = []
                seen_urls = set()
                try:
                    config_args: Dict[str, Any] = {
                        "temperature": temperature,
                        "max_output_tokens": max_tokens,
                    }
                    if system_instruction:
                        config_args["system_instruction"] = system_instruction
                    if use_search_tool:
                        config_args["tools"] = [types.Tool(google_search=types.GoogleSearch())]

                    response_stream = client.models.generate_content_stream(
                        model=current_model,
                        contents=contents,
                        config=types.GenerateContentConfig(**config_args)
                    )
                    for chunk in response_stream:
                        if use_search_tool:
                            for src in _extract_gemini_grounding_sources(chunk):
                                if src["url"] not in seen_urls:
                                    seen_urls.add(src["url"])
                                    collected_grounding.append(src)
                        if chunk.text:
                            emitted_any = True
                            yield chunk.text
                    if collected_grounding and on_web_sources is not None:
                        on_web_sources(collected_grounding)
                    return
                except Exception as exc:
                    err_low = str(exc).lower()
                    if not emitted_any and use_search_tool and _should_disable_search_tool_on_error(err_low):
                        if any(tok in err_low for tok in ("429", "resource_exhausted", "resourceexhausted", "quota", "billing", "403", "permission_denied")):
                            _mark_google_search_grounding_cooldown(self.api_key, seconds=600.0)
                        use_search_tool = False
                        logger.info(
                            f"GoogleSearch grounding unavailable during streaming on {current_model}; retrying cleanly without Search tool."
                        )
                        continue
                    if any(
                        ind in err_low
                        for ind in ("503", "504", "deadline", "unavailable", "overloaded", "429", "timeout")
                    ):
                        _mark_model_cooldown(current_model, seconds=120.0)
                    logger.warning(f"Gemini streaming failed on {current_model}: {exc}. Trying fallback...")
                    break

        # If streaming failed completely, fallback to non-streaming text generator
        fb_sources: List[Dict[str, Any]] = []
        fb_kwargs: Dict[str, Any] = {"media_parts": media_parts}
        if conversation_turns:
            fb_kwargs["conversation_turns"] = conversation_turns
        if enable_web_search:
            fb_kwargs["enable_web_search"] = True
            fb_kwargs["grounding_sources_out"] = fb_sources
        full_text = self.generate_text(
            prompt,
            system_instruction,
            temperature,
            max_tokens,
            **fb_kwargs,
        )
        if fb_sources and on_web_sources is not None:
            on_web_sources(fb_sources)
        words = full_text.split(" ")
        for i in range(0, len(words), 3):
            yield " ".join(words[i:i+3]) + " "


# ============================================================================
# OpenAI Provider (Optional Fallback — Amendment 2)
# ============================================================================

class OpenAIProvider(BaseAIProvider):
    """OpenAI API Provider (Optional fallback, skipped if no key configured)."""

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        self.api_key = (api_key or os.getenv("OPENAI_API_KEY") or settings.OPENAI_API_KEY or "").strip()
        self.model = (model or os.getenv("OPENAI_MODEL") or settings.OPENAI_MODEL or "gpt-4o-mini").strip()

    def is_available(self) -> bool:
        return bool(self.api_key)

    def get_model_name(self) -> str:
        return f"OpenAI ({self.model})"

    def test_connection(self) -> Tuple[bool, str]:
        if not self.is_available():
            return False, "NOT CONFIGURED: OPENAI_API_KEY is not set."
        try:
            client = get_pooled_openai_client(self.api_key, timeout=6.0)
            client.models.retrieve(self.model)
            # Probe actual inference quota so $0 credit balances are detected immediately
            client.responses.create(
                model=self.model,
                input="ok",
                max_output_tokens=16,
            )
            return True, "SUCCESS"
        except Exception as exc:
            raw_err = str(exc)
            sanitized = re.sub(r'sk-[A-Za-z0-9-_]{20,}', '[REDACTED]', raw_err)
            if "credit" in sanitized.lower() or "insufficient_quota" in sanitized.lower():
                return False, f"NO CREDITS: {sanitized}"
            return False, f"FAILED: {sanitized}"

    @staticmethod
    def _build_user_content(prompt: str, media_parts: Optional[List[Dict[str, Any]]] = None) -> Any:
        image_parts = [
            mp for mp in (media_parts or [])
            if mp.get("data") and str(mp.get("mime_type", "")).startswith("image/")
        ]
        if not image_parts:
            return prompt
        content: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]
        for mp in image_parts:
            b64 = base64.b64encode(mp["data"]).decode("ascii")
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:{mp['mime_type']};base64,{b64}"},
            })
        return content

    @staticmethod
    def _build_chat_messages(
        prompt: str,
        system_instruction: str = "",
        media_parts: Optional[List[Dict[str, Any]]] = None,
        conversation_turns: Optional[List[Dict[str, str]]] = None,
    ) -> List[Dict[str, Any]]:
        messages: List[Dict[str, Any]] = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        for turn in (conversation_turns or []):
            text_val = str(turn.get("content") or "").strip()
            if not text_val:
                continue
            role = "assistant" if str(turn.get("role") or "").lower() in ("assistant", "model") else "user"
            messages.append({"role": role, "content": text_val})
        messages.append({"role": "user", "content": OpenAIProvider._build_user_content(prompt, media_parts)})
        return messages

    def generate_text(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        media_parts: Optional[List[Dict[str, Any]]] = None,
        conversation_turns: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        if not self.is_available():
            raise RuntimeError("OpenAI API key is not configured.")

        client = get_pooled_openai_client(self.api_key, timeout=60.0)
        messages = self._build_chat_messages(
            prompt,
            system_instruction=system_instruction,
            media_parts=media_parts,
            conversation_turns=conversation_turns,
        )

        resp = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return resp.choices[0].message.content or ""

    def stream_text(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        media_parts: Optional[List[Dict[str, Any]]] = None,
        conversation_turns: Optional[List[Dict[str, str]]] = None,
    ) -> Generator[str, None, None]:
        if not self.is_available():
            raise RuntimeError("OpenAI API key is not configured.")

        client = get_pooled_openai_client(self.api_key, timeout=60.0)
        messages = self._build_chat_messages(
            prompt,
            system_instruction=system_instruction,
            media_parts=media_parts,
            conversation_turns=conversation_turns,
        )

        stream = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True
        )
        for chunk in stream:
            delta = chunk.choices[0].delta.content if chunk.choices else ""
            if delta:
                yield delta

    def generate_with_tools(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        system_instruction: str = "",
        temperature: float = 0.2,
        max_tokens: int = 2200,
    ) -> ToolTurnResult:
        """Calls OpenAI Responses API (`client.responses.create`) with structured function tools."""
        if not self.is_available():
            raise ValueError("OpenAI API key is not configured.")

        client = get_pooled_openai_client(self.api_key, timeout=30.0)
        oai_tools = [
            {
                "type": "function",
                "name": t["name"],
                "description": t.get("description", ""),
                "parameters": _sanitize_tool_schema(
                    t.get("parameters") or {"type": "object", "properties": {}}
                ),
                "strict": False,
            }
            for t in (tools or [])
        ]

        input_items: List[Dict[str, Any]] = []
        for msg in messages:
            role = msg.get("role", "user")
            if role == "user":
                media_parts = msg.get("media_parts") or []
                if media_parts:
                    input_items.append({"role": "user", "content": self._build_user_content(str(msg.get("content") or ""), media_parts)})
                else:
                    input_items.append({"role": "user", "content": str(msg.get("content") or "")})
            elif role == "assistant":
                if msg.get("content"):
                    input_items.append({"role": "assistant", "content": str(msg["content"])})
                for tc in msg.get("tool_calls", []):
                    args = tc.get("arguments")
                    args_str = args if isinstance(args, str) else json.dumps(args or {})
                    input_items.append(
                        {
                            "type": "function_call",
                            "call_id": str(tc.get("call_id") or f"oai_{tc.get('name', 'tool')}"),
                            "name": str(tc.get("name", "")),
                            "arguments": args_str,
                        }
                    )
            elif role == "tool":
                raw_res = msg.get("result")
                output_str = raw_res if isinstance(raw_res, str) else json.dumps(raw_res, default=str)
                input_items.append(
                    {
                        "type": "function_call_output",
                        "call_id": str(msg.get("call_id") or f"oai_{msg.get('name', 'tool')}"),
                        "output": output_str,
                    }
                )

        try:
            kwargs: Dict[str, Any] = {
                "model": self.model,
                "input": input_items,
                "temperature": temperature,
                "max_output_tokens": max(16, int(max_tokens)),
            }
            if system_instruction:
                kwargs["instructions"] = system_instruction
            if oai_tools:
                kwargs["tools"] = oai_tools

            resp = client.responses.create(**kwargs)

            calls: List[ProviderToolCall] = []
            text_chunks: List[str] = []
            for item in (getattr(resp, "output", None) or []):
                item_type = getattr(item, "type", None)
                if item_type == "function_call":
                    raw_args = getattr(item, "arguments", "{}") or "{}"
                    try:
                        parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                    except json.JSONDecodeError:
                        parsed_args = {"_raw": raw_args}
                    if not isinstance(parsed_args, dict):
                        parsed_args = {"value": parsed_args}
                    calls.append(
                        ProviderToolCall(
                            call_id=str(getattr(item, "call_id", None) or getattr(item, "id", None) or f"oai_call_{len(calls)}"),
                            name=str(getattr(item, "name", "")),
                            arguments=parsed_args,
                        )
                    )
                elif item_type == "message":
                    for block in (getattr(item, "content", None) or []):
                        b_text = getattr(block, "text", None)
                        if b_text:
                            text_chunks.append(str(b_text))

            final_text = "".join(text_chunks).strip() or str(getattr(resp, "output_text", "") or "").strip()
            return ToolTurnResult(
                text=final_text,
                tool_calls=calls,
                model=self.model,
                provider="openai",
                response_id=getattr(resp, "id", None),
                finish_reason="tool_calls" if calls else "stop",
            )
        except Exception as exc:
            sanitized = re.sub(r'sk-[A-Za-z0-9-_]{20,}', '[REDACTED]', str(exc))
            raise RuntimeError(f"OpenAI Responses tool-calling error: {sanitized}") from None


# ============================================================================
# Grok Provider (xAI Fallback — OpenAI-Compatible API)
# ============================================================================

def _redact_api_secret(text: str) -> str:
    s = re.sub(r'AIza[0-9A-Za-z-_]{35}', '[REDACTED]', text or "")
    s = re.sub(r'key=[^&\s]+', 'key=[REDACTED]', s)
    s = re.sub(r'sk-[A-Za-z0-9-_]{20,}', '[REDACTED]', s)
    s = re.sub(r'xai-[A-Za-z0-9-_]{20,}', '[REDACTED]', s)
    return s


class GrokProvider(BaseAIProvider):
    """xAI Grok API Provider (OpenAI-compatible endpoint: https://api.x.ai/v1).

    Reads XAI_API_KEY or GROK_API_KEY and serves as the primary fallback when Gemini is unavailable.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        settings.reload()
        self.api_key = (
            api_key
            or os.getenv("GROQ_API_KEY")
            or os.getenv("GROK_API_KEY")
            or os.getenv("XAI_API_KEY")
            or settings.GROK_API_KEY
            or ""
        ).strip()
        self.model = (
            model
            or os.getenv("GROQ_MODEL")
            or os.getenv("GROK_MODEL")
            or os.getenv("XAI_MODEL")
            or settings.GROK_MODEL
            or "grok-3-mini"
        ).strip()
        self.base_url = (
            base_url
            or os.getenv("GROQ_BASE_URL")
            or os.getenv("GROK_BASE_URL")
            or os.getenv("XAI_BASE_URL")
            or settings.GROK_BASE_URL
            or "https://api.x.ai/v1"
        ).strip().rstrip("/")

    def is_available(self) -> bool:
        return bool(self.api_key)

    def get_model_name(self) -> str:
        return f"Grok ({self.model})"

    def test_connection(self) -> Tuple[bool, str]:
        if not self.is_available():
            return False, "NOT CONFIGURED: XAI_API_KEY or GROK_API_KEY is not set."
        try:
            client = get_pooled_openai_client(self.api_key, timeout=8.0, base_url=self.base_url)
            client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": "ok"}],
                max_tokens=8,
            )
            return True, "SUCCESS"
        except Exception as exc:
            sanitized = _redact_api_secret(str(exc))
            low = sanitized.lower()
            if "credit" in low or "insufficient_quota" in low or "quota" in low:
                return False, f"NO CREDITS: {sanitized}"
            return False, f"FAILED: {sanitized}"

    @staticmethod
    def _build_user_content(prompt: str, media_parts: Optional[List[Dict[str, Any]]] = None) -> Any:
        return OpenAIProvider._build_user_content(prompt, media_parts)

    def generate_text(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        media_parts: Optional[List[Dict[str, Any]]] = None,
        conversation_turns: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        if not self.is_available():
            raise RuntimeError("Grok API key is not configured.")
        client = get_pooled_openai_client(self.api_key, timeout=60.0, base_url=self.base_url)
        messages = OpenAIProvider._build_chat_messages(
            prompt,
            system_instruction=system_instruction,
            media_parts=media_parts,
            conversation_turns=conversation_turns,
        )
        resp = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return resp.choices[0].message.content or ""

    def stream_text(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        media_parts: Optional[List[Dict[str, Any]]] = None,
        conversation_turns: Optional[List[Dict[str, str]]] = None,
    ) -> Generator[str, None, None]:
        if not self.is_available():
            raise RuntimeError("Grok API key is not configured.")
        client = get_pooled_openai_client(self.api_key, timeout=60.0, base_url=self.base_url)
        messages = OpenAIProvider._build_chat_messages(
            prompt,
            system_instruction=system_instruction,
            media_parts=media_parts,
            conversation_turns=conversation_turns,
        )
        stream = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
        for chunk in stream:
            delta = chunk.choices[0].delta.content if chunk.choices else ""
            if delta:
                yield delta

    def generate_with_tools(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        system_instruction: str = "",
        temperature: float = 0.2,
        max_tokens: int = 2200,
    ) -> ToolTurnResult:
        """Calls Grok Chat Completions API with OpenAI-compatible tool definitions."""
        if not self.is_available():
            raise ValueError("Grok API key is not configured.")
        client = get_pooled_openai_client(self.api_key, timeout=30.0, base_url=self.base_url)
        chat_msgs: List[Dict[str, Any]] = []
        if system_instruction:
            chat_msgs.append({"role": "system", "content": system_instruction})
        for msg in messages:
            role = msg.get("role", "user")
            if role == "tool":
                raw_res = msg.get("result")
                out_str = raw_res if isinstance(raw_res, str) else json.dumps(raw_res, default=str)
                chat_msgs.append({
                    "role": "tool",
                    "tool_call_id": str(msg.get("call_id") or f"grok_{msg.get('name', 'tool')}"),
                    "content": out_str,
                })
            elif role == "assistant":
                entry: Dict[str, Any] = {"role": "assistant", "content": str(msg.get("content") or "")}
                tcs = msg.get("tool_calls") or []
                if tcs:
                    entry["tool_calls"] = [
                        {
                            "id": str(tc.get("call_id") or f"grok_tc_{i}"),
                            "type": "function",
                            "function": {
                                "name": str(tc.get("name", "")),
                                "arguments": tc.get("arguments") if isinstance(tc.get("arguments"), str) else json.dumps(tc.get("arguments") or {}),
                            },
                        }
                        for i, tc in enumerate(tcs)
                    ]
                chat_msgs.append(entry)
            else:
                media_parts = msg.get("media_parts") or []
                if media_parts:
                    chat_msgs.append({"role": "user", "content": self._build_user_content(str(msg.get("content") or ""), media_parts)})
                else:
                    chat_msgs.append({"role": "user", "content": str(msg.get("content") or "")})

        grok_tools = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": _sanitize_tool_schema(t.get("parameters") or {"type": "object", "properties": {}}),
                },
            }
            for t in (tools or [])
        ]
        try:
            kwargs: Dict[str, Any] = {
                "model": self.model,
                "messages": chat_msgs,
                "temperature": temperature,
                "max_tokens": max(16, int(max_tokens)),
            }
            if grok_tools:
                kwargs["tools"] = grok_tools
            resp = client.chat.completions.create(**kwargs)
            choice_msg = resp.choices[0].message if resp.choices else None
            calls: List[ProviderToolCall] = []
            for tc in (getattr(choice_msg, "tool_calls", None) or []):
                fn = getattr(tc, "function", None)
                if not fn:
                    continue
                raw_args = getattr(fn, "arguments", "{}") or "{}"
                try:
                    parsed = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except json.JSONDecodeError:
                    parsed = {"_raw": raw_args}
                calls.append(
                    ProviderToolCall(
                        call_id=str(getattr(tc, "id", None) or f"grok_call_{len(calls)}"),
                        name=str(getattr(fn, "name", "")),
                        arguments=parsed if isinstance(parsed, dict) else {"value": parsed},
                    )
                )
            return ToolTurnResult(
                text=str(getattr(choice_msg, "content", "") or "").strip(),
                tool_calls=calls,
                model=self.model,
                provider="grok",
                response_id=getattr(resp, "id", None),
                finish_reason="tool_calls" if calls else "stop",
            )
        except Exception as exc:
            raise RuntimeError(f"Grok tool-calling error: {_redact_api_secret(str(exc))}") from None


# ============================================================================
# Offline Mock Provider (Deterministic Local Fallback)
# ============================================================================

class OfflineMockProvider(BaseAIProvider):
    """Offline/Local Rule-based Provider for deterministic, zero-network operation."""

    def __init__(self):
        self.model_name = "Offline Academic Model (Deterministic)"

    def is_available(self) -> bool:
        return True

    def get_model_name(self) -> str:
        return self.model_name

    def test_connection(self) -> Tuple[bool, str]:
        return True, "SUCCESS: Offline local model ready."

    def generate_text(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        media_parts: Optional[List[Dict[str, Any]]] = None,
        conversation_turns: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        if media_parts:
            names = ", ".join(mp.get("filename") or mp.get("mime_type", "file") for mp in media_parts)
            doc_note = ""
            if "ATTACHED DOCUMENT" in prompt.upper():
                doc_note = "\n\nExtracted text from your attached document(s) was received and can be summarized once an online AI key is connected."
            return (
                f"I received your attachment(s): **{names}**.\n\n"
                "Currently the tutor is running in **Offline Mode**, so visual reading of images/scanned PDFs "
                "requires an active **Gemini** (primary) or **Grok** (fallback) API key configured in **Settings**."
                f"{doc_note}"
            )
        p_lower = prompt.lower()

        # When live web research retrieved sources in offline/rate-limited fallback mode,
        # synthesize directly from those verified multi-website excerpts with clickable links.
        if "web research sources" in prompt.lower() and "[web result " in p_lower:
            web_blocks = re.findall(
                r"\[Web Result \d+\]\s*(.+?)\nURL:\s*(https?://\S+)\nDomain:\s*([^\n]+)\nRetrieved Content:\n([\s\S]*?)(?=\n\n---|\n=+\n|\Z)",
                prompt,
            )
            if web_blocks:
                parts = [
                    "### Real-Time Web Research Summary\n",
                    "_Note: Online AI synthesis is temporarily offline/rate-limited, so here are the key findings directly retrieved from multiple live websites:_\n",
                ]
                for idx_w, (title, url, domain, body) in enumerate(web_blocks[:4], start=1):
                    snippet = re.sub(r"\s+", " ", body).strip()[:420]
                    parts.append(f"**{idx_w}. [{title.strip()}]({url.strip()})** ({domain.strip()})\n{snippet}\n")
                return "\n".join(parts)

        if any(w in p_lower for w in ["student message:", "hello", "hey"]) or re.search(r"\b(hi|hello|hey|good morning|good evening|thanks|thank you)\b", p_lower):
            if "student message:" in p_lower or len(p_lower) < 80:
                return (
                    "Hello! I'm your **AI Academic Tutor**. Ask me anything about your syllabus, "
                    "uploaded lecture notes, Python/CS concepts, or ask me to generate practice questions!"
                )

        # Syllabus / Courses query inside Offline fallback
        if "student courses & syllabus context:" in prompt.lower() and any(
            k in p_lower for k in ["syllabus", "subject", "course", "unit", "topic", "study"]
        ):
            marker = "STUDENT COURSES & SYLLABUS CONTEXT:"
            section = prompt.split(marker, 1)[-1].split("STUDENT ", 1)[0].strip()
            if section:
                return f"Here is your current syllabus and course overview:\n\n{section}\n\nLet me know which unit or topic you want to study next!"

        # Goal Planning
        if any(w in p_lower for w in ["plan", "schedule", "timetable", "prepare"]):
            return (
                "### 7-Day Autonomous Study Plan & Exam Preparation\n\n"
                "**Goal**: Master high-value topics, resolve weaknesses, and complete practice mock tests.\n\n"
                "- **Day 1: Core Fundamentals & Syntax**\n"
                "  - Review Lecture Notes & run basic test snippets.\n"
                "- **Day 2: Control Flow & Logic**\n"
                "  - Solve 5 pattern printing and condition logic problems.\n"
                "- **Day 3: Data Structures & Collections**\n"
                "  - Memory mutability, indexing, slicing, comprehensions.\n"
                "- **Day 4: Functions & Modularity**\n"
                "  - Parameter passing, scope, error handling with try-except.\n"
                "- **Day 5: Applied Practice & Mini-Projects**\n"
                "  - Core problem solving and implementation.\n"
                "- **Day 6: Mock Assessment**\n"
                "  - Take timed 45-minute practice test covering Units 1-5.\n"
                "- **Day 7: Final Formula & Weakness Revision**\n"
                "  - High-yield summary review and exam readiness confirmation.\n"
            )

        # Coding / Python
        if any(w in p_lower for w in ["code", "python", "function", "debug"]):
            return (
                "### Python Concept & Implementation Guide\n\n"
                "**Explanation**:\n"
                "In Python, clean execution relies on appropriate data structures and exception handling.\n\n"
                "```python\n"
                "def process_student_data(records: list[dict]) -> dict:\n"
                "    summary = {'total': len(records), 'passed': 0, 'top_score': 0.0}\n"
                "    for item in records:\n"
                "        score = item.get('score', 0)\n"
                "        if score >= 50:\n"
                "            summary['passed'] += 1\n"
                "        if score > summary['top_score']:\n"
                "            summary['top_score'] = score\n"
                "    return summary\n\n"
                "sample = [{'name': 'Alice', 'score': 92}, {'name': 'Bob', 'score': 74}]\n"
                "print(process_student_data(sample))\n"
                "```\n\n"
                "**Key Takeaways**:\n"
                "1. Always use defensive `dict.get()` lookups.\n"
                "2. Keep functions pure and testable.\n"
            )

        # Mathematics
        if any(w in p_lower for w in ["math", "calculate", "solve", "matrix", "integral"]):
            return (
                "### Step-by-Step Mathematical Derivation\n\n"
                "1. **Problem Statement**: Analyze the given mathematical expression.\n"
                "2. **Identified Formula**: Apply standard algebraic reduction.\n"
                "3. **Step 1**: Group like terms and factor common multipliers.\n"
                "4. **Step 2**: Evaluate intermediate terms and simplify fractions.\n"
                "5. **Final Result**: The verified exact solution is derived with full working shown.\n"
            )

        # Default Academic Explanation
        return (
            f"### Academic Concept Overview\n\n"
            f"Based on your query: **{prompt[:80]}**\n\n"
            "**Key Concept Definition**:\n"
            "This topic represents a foundational building block in the syllabus. It connects theoretical principles with practical application in academic examinations.\n\n"
            "**Key Points to Remember**:\n"
            "- Understand the core definitions and standard notation.\n"
            "- Practice representative exam questions and review past exam patterns.\n"
            "- Pay attention to boundary conditions and edge cases in practice exercises.\n"
        )

    def stream_text(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        media_parts: Optional[List[Dict[str, Any]]] = None,
        conversation_turns: Optional[List[Dict[str, str]]] = None,
    ) -> Generator[str, None, None]:
        full_text = self.generate_text(
            prompt,
            system_instruction,
            temperature,
            max_tokens,
            media_parts=media_parts,
            conversation_turns=conversation_turns,
        )
        words = full_text.split(" ")
        for i in range(0, len(words), 4):
            yield " ".join(words[i:i+4]) + " "

    def generate_with_tools(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        system_instruction: str = "",
        temperature: float = 0.2,
        max_tokens: int = 2000,
    ) -> ToolTurnResult:
        """Offline fallback returns a deterministic text turn (tool orchestration runs natively)."""
        last_user = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                last_user = str(m.get("content") or "")
                break
        return ToolTurnResult(
            text=self.generate_text(last_user, system_instruction, temperature, max_tokens),
            tool_calls=[],
            model=self.model_name,
            provider="offline",
            finish_reason="stop",
        )


# ============================================================================
# Circuit Breaker & Health Tracking (Amendment 1 & 3)
# ============================================================================

class CircuitBreaker:
    """Thread-safe circuit breaker preventing cascading failures to remote AI APIs."""

    def __init__(self, failure_threshold: int = 3, cooldown_seconds: float = 30.0):
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self.consecutive_failures = 0
        self.last_failure_time: Optional[float] = None
        self.state = "CLOSED"  # CLOSED | OPEN | HALF_OPEN
        self.last_error: Optional[str] = None
        self.total_requests = 0
        self.total_failures = 0
        self.latencies: List[float] = []
        self._lock = threading.Lock()

    def trip_open(self, reason: Optional[str] = None) -> None:
        with self._lock:
            self.consecutive_failures = self.failure_threshold
            self.last_failure_time = time.time()
            self.state = "OPEN"
            if reason is not None:
                self.last_error = reason

    def reset(self) -> None:
        with self._lock:
            self.consecutive_failures = 0
            self.last_failure_time = None
            self.state = "CLOSED"
            self.last_error = None

    def record_success(self, duration_ms: float) -> None:
        with self._lock:
            self.consecutive_failures = 0
            self.state = "CLOSED"
            self.last_error = None
            self.total_requests += 1
            self.latencies.append(duration_ms)
            if len(self.latencies) > 50:
                self.latencies.pop(0)

    def record_failure(self) -> None:
        with self._lock:
            self.consecutive_failures += 1
            self.total_failures += 1
            self.total_requests += 1
            self.last_failure_time = time.time()
            if self.consecutive_failures >= self.failure_threshold:
                self.state = "OPEN"
                logger.warning(
                    f"Circuit breaker tripped to OPEN after {self.consecutive_failures} consecutive failures. "
                    f"Cooling down for {self.cooldown_seconds}s."
                )

    def can_attempt(self) -> bool:
        with self._lock:
            if self.state == "CLOSED":
                return True
            if self.state == "OPEN":
                if self.last_failure_time and (time.time() - self.last_failure_time) > self.cooldown_seconds:
                    self.state = "HALF_OPEN"
                    logger.info("Circuit breaker transitioning to HALF_OPEN (probing remote API).")
                    return True
                return False
            if self.state == "HALF_OPEN":
                return True
            return True

    def get_stats(self) -> Dict[str, Any]:
        with self._lock:
            avg_lat = round(sum(self.latencies) / len(self.latencies), 1) if self.latencies else 0.0
            sorted_lat = sorted(self.latencies)
            p95_lat = round(sorted_lat[int(len(sorted_lat) * 0.95)], 1) if sorted_lat else 0.0
            return {
                "state": self.state,
                "consecutive_failures": self.consecutive_failures,
                "total_requests": self.total_requests,
                "total_failures": self.total_failures,
                "avg_latency_ms": avg_lat,
                "p95_latency_ms": p95_lat,
            }


# ============================================================================
# AI Provider Manager (Central Resilient Orchestration)
# ============================================================================

class AIProviderManager:
    """Manages provider resolution, circuit breaker status, model fallbacks, and telemetry."""

    _instance: Optional[AIProviderManager] = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._init_manager()
            return cls._instance

    def _init_manager(self):
        self.gemini_circuit = CircuitBreaker(failure_threshold=3, cooldown_seconds=30.0)
        self.grok_circuit = CircuitBreaker(failure_threshold=3, cooldown_seconds=30.0)
        self.openai_circuit = CircuitBreaker(failure_threshold=3, cooldown_seconds=30.0)
        self._telemetry_cache: Optional[Tuple[Tuple[Any, ...], float, Dict[str, Any]]] = None
        self._telemetry_ttl_seconds = 120.0

    def invalidate_telemetry_cache(self) -> None:
        with self._lock:
            self._telemetry_cache = None

    @staticmethod
    def _effective_choice(preferred: Optional[str] = None) -> str:
        """Resolves provider choice so explicit PREFERRED_PROVIDER beats legacy AI_PROVIDER=auto."""
        if preferred and preferred.strip():
            return preferred.strip().lower()
        pref_env = (settings.PREFERRED_PROVIDER or "").strip().lower()
        ai_env = (os.getenv("AI_PROVIDER") or "").strip().lower()
        if pref_env and pref_env != "auto":
            return pref_env
        if ai_env and ai_env != "auto":
            return ai_env
        return pref_env or ai_env or "gemini"

    def get_active_provider(self, preferred: Optional[str] = None) -> BaseAIProvider:
        """Resolves the active provider respecting configuration and circuit breakers."""
        settings.reload()
        choice = self._effective_choice(preferred)

        if choice == "gemini":
            gemini = GeminiProvider()
            if gemini.is_available() and self.gemini_circuit.can_attempt():
                return gemini

        elif choice == "grok":
            grok = GrokProvider()
            if grok.is_available() and self.grok_circuit.can_attempt():
                return grok

        elif choice == "openai":
            openai_p = OpenAIProvider()
            if openai_p.is_available() and self.openai_circuit.can_attempt():
                return openai_p

        elif choice == "offline":
            return OfflineMockProvider()

        # Primary -> fallback chain: Gemini -> Grok -> OpenAI (optional legacy) -> Offline
        gemini = GeminiProvider()
        if gemini.is_available() and self.gemini_circuit.can_attempt():
            return gemini

        grok = GrokProvider()
        if grok.is_available() and self.grok_circuit.can_attempt():
            return grok

        openai_p = OpenAIProvider()
        if openai_p.is_available() and self.openai_circuit.can_attempt():
            return openai_p

        return OfflineMockProvider()

    def _resolve_provider_order(self, preferred: Optional[str] = None) -> List[str]:
        choice = self._effective_choice(preferred)
        if choice == "offline":
            return ["offline"]
        if choice == "grok":
            return ["grok", "gemini", "offline"]
        if choice == "openai":
            return ["openai", "gemini", "offline"]
        return ["gemini", "grok", "openai", "offline"]

    def generate_text_with_resilience(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        media_parts: Optional[List[Dict[str, Any]]] = None,
        preferred: Optional[str] = None,
        enable_web_search: bool = False,
        web_sources_out: Optional[List[Dict[str, Any]]] = None,
        conversation_turns: Optional[List[Dict[str, str]]] = None,
    ) -> Tuple[str, str, str, bool]:
        """Executes generation with Gemini primary and Grok fallback (OpenAI optional legacy).

        Returns: (text, provider_name, model_name, is_fallback)
        """
        settings.reload()
        choice = self._effective_choice(preferred)
        order = self._resolve_provider_order(preferred)
        extra_kwargs: Dict[str, Any] = {}
        if media_parts:
            extra_kwargs["media_parts"] = media_parts
        if conversation_turns:
            extra_kwargs["conversation_turns"] = conversation_turns
        attempted = 0

        for name in order:
            if name == "gemini":
                gemini = GeminiProvider()
                if gemini.is_available() and self.gemini_circuit.can_attempt():
                    t0 = time.time()
                    is_fb = attempted > 0
                    attempted += 1
                    try:
                        gemini_kwargs = dict(extra_kwargs)
                        if enable_web_search:
                            gemini_kwargs["enable_web_search"] = True
                            if web_sources_out is not None:
                                gemini_kwargs["grounding_sources_out"] = web_sources_out
                        text = gemini.generate_text(prompt, system_instruction, temperature, max_tokens, **gemini_kwargs)
                        duration = (time.time() - t0) * 1000
                        self.gemini_circuit.record_success(duration)
                        return text, "Gemini", gemini.model, is_fb
                    except Exception as exc:
                        self.gemini_circuit.record_failure()
                        logger.warning(f"Gemini provider failed in manager: {exc}. Trying next in chain...")

            elif name == "grok":
                grok = GrokProvider()
                if grok.is_available() and self.grok_circuit.can_attempt():
                    t0 = time.time()
                    is_fb = attempted > 0
                    attempted += 1
                    try:
                        text = grok.generate_text(prompt, system_instruction, temperature, max_tokens, **extra_kwargs)
                        duration = (time.time() - t0) * 1000
                        self.grok_circuit.record_success(duration)
                        return text, "Grok", grok.model, is_fb
                    except Exception as exc:
                        err_str = str(exc).lower()
                        if any(tok in err_str for tok in ("insufficient_quota", "credit_balance_exhausted", "no credits")):
                            self.grok_circuit.trip_open("Grok API credit balance exhausted.")
                        elif any(tok in err_str for tok in ("401", "expired", "invalid_api_key", "authentication")):
                            self.grok_circuit.trip_open("Grok API key invalid or expired (401).")
                        else:
                            self.grok_circuit.record_failure()
                        logger.warning(f"Grok provider failed in manager: {_redact_api_secret(str(exc))}. Trying next in chain...")

            elif name == "openai":
                openai_p = OpenAIProvider()
                if openai_p.is_available() and self.openai_circuit.can_attempt():
                    t0 = time.time()
                    is_fb = attempted > 0
                    attempted += 1
                    try:
                        text = openai_p.generate_text(prompt, system_instruction, temperature, max_tokens, **extra_kwargs)
                        duration = (time.time() - t0) * 1000
                        self.openai_circuit.record_success(duration)
                        return text, "OpenAI", openai_p.model, is_fb
                    except Exception as exc:
                        err_str = str(exc).lower()
                        if any(tok in err_str for tok in ("insufficient_quota", "credit_balance_exhausted")):
                            self.openai_circuit.trip_open(
                                "OpenAI API credit balance exhausted (429 insufficient_quota). Add billing credits or switch to Gemini."
                            )
                        elif any(tok in err_str for tok in ("401", "expired", "invalid_api_key", "authentication")):
                            self.openai_circuit.trip_open("OpenAI API key invalid or expired (401).")
                        else:
                            self.openai_circuit.record_failure()
                        logger.warning(f"OpenAI provider failed in manager: {exc}. Trying next in chain...")

        # Fallback to Offline Mock
        offline = OfflineMockProvider()
        text = offline.generate_text(prompt, system_instruction, temperature, max_tokens, **extra_kwargs)
        return text, "Offline", offline.get_model_name(), choice != "offline"

    def stream_text_with_resilience(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        preferred: Optional[str] = None,
        media_parts: Optional[List[Dict[str, Any]]] = None,
        enable_web_search: bool = False,
        conversation_turns: Optional[List[Dict[str, str]]] = None,
    ) -> Generator[Dict[str, Any], None, None]:
        """Executes streaming generation with Gemini primary -> Grok fallback -> Offline."""
        settings.reload()
        order = self._resolve_provider_order(preferred)
        extra_kwargs: Dict[str, Any] = {}
        if media_parts:
            extra_kwargs["media_parts"] = media_parts
        if conversation_turns:
            extra_kwargs["conversation_turns"] = conversation_turns

        candidates: List[Tuple[str, BaseAIProvider]] = []
        for name in order:
            if name == "gemini":
                gemini = GeminiProvider()
                if gemini.is_available() and self.gemini_circuit.can_attempt():
                    candidates.append(("Gemini", gemini))
            elif name == "grok":
                grok = GrokProvider()
                if grok.is_available() and self.grok_circuit.can_attempt():
                    candidates.append(("Grok", grok))
            elif name == "openai":
                openai_p = OpenAIProvider()
                if openai_p.is_available() and self.openai_circuit.can_attempt():
                    candidates.append(("OpenAI", openai_p))

        for idx, (label, prov) in enumerate(candidates):
            t0 = time.time()
            emitted_any = False
            prov_model = getattr(prov, "model", prov.get_model_name())
            next_target = candidates[idx + 1][0] if idx + 1 < len(candidates) else "Offline"
            collected_web_sources: List[Dict[str, Any]] = []
            try:
                yield {"type": "provider_info", "provider": label, "model": prov_model}
                stream_call_kwargs = dict(extra_kwargs)
                if enable_web_search and label == "Gemini":
                    stream_call_kwargs["enable_web_search"] = True
                    stream_call_kwargs["on_web_sources"] = collected_web_sources.extend
                for chunk in prov.stream_text(prompt, system_instruction, temperature, max_tokens, **stream_call_kwargs):
                    emitted_any = True
                    yield {"type": "token", "text": chunk}
                duration = (time.time() - t0) * 1000
                if label == "Gemini":
                    self.gemini_circuit.record_success(duration)
                elif label == "Grok":
                    self.grok_circuit.record_success(duration)
                else:
                    self.openai_circuit.record_success(duration)
                if collected_web_sources:
                    yield {"type": "web_sources", "sources": collected_web_sources}
                yield {"type": "done", "provider": label, "model": prov_model}
                return
            except Exception as exc:
                err_str = str(exc).lower()
                if label == "Gemini":
                    self.gemini_circuit.record_failure()
                elif label == "Grok":
                    if any(tok in err_str for tok in ("insufficient_quota", "credit_balance_exhausted", "no credits")):
                        self.grok_circuit.trip_open("Grok API credit balance exhausted.")
                    elif any(tok in err_str for tok in ("401", "expired", "invalid_api_key", "authentication")):
                        self.grok_circuit.trip_open("Grok API key invalid or expired (401).")
                    else:
                        self.grok_circuit.record_failure()
                elif any(tok in err_str for tok in ("insufficient_quota", "credit_balance_exhausted")):
                    self.openai_circuit.trip_open(
                        "OpenAI API credit balance exhausted (429 insufficient_quota). Add billing credits or switch to Gemini."
                    )
                elif any(tok in err_str for tok in ("401", "expired", "invalid_api_key", "authentication")):
                    self.openai_circuit.trip_open("OpenAI API key invalid or expired (401).")
                else:
                    self.openai_circuit.record_failure()
                logger.warning(f"{label} streaming failed (emitted={emitted_any}): {_redact_api_secret(str(exc))}. Triggering provider fallback...")
                yield {
                    "type": "provider_switch",
                    "from_provider": label,
                    "to_provider": next_target,
                    "reason": _redact_api_secret(str(exc)),
                    "action": "restart"
                }

        # Fallback to OfflineMockProvider
        offline = OfflineMockProvider()
        yield {"type": "provider_info", "provider": "Offline", "model": offline.get_model_name()}
        for chunk in offline.stream_text(prompt, system_instruction, temperature, max_tokens, **extra_kwargs):
            yield {"type": "token", "text": chunk}
        yield {"type": "done", "provider": "Offline", "model": offline.get_model_name()}


    def get_telemetry(self, force_refresh: bool = False) -> Dict[str, Any]:
        """Returns health, circuit states, and diagnostics (short TTL-cached per key/model signature)."""
        settings.reload()
        gemini = GeminiProvider()
        grok = GrokProvider()
        openai_p = OpenAIProvider()

        sig = (
            hashlib.sha256(gemini.api_key.encode("utf-8")).hexdigest()[:12] if gemini.api_key else "",
            gemini.model,
            hashlib.sha256(grok.api_key.encode("utf-8")).hexdigest()[:12] if grok.api_key else "",
            grok.model,
            hashlib.sha256(openai_p.api_key.encode("utf-8")).hexdigest()[:12] if openai_p.api_key else "",
            openai_p.model,
            self.gemini_circuit.state,
            self.grok_circuit.state,
            self.openai_circuit.state,
            self._effective_choice(),
        )

        now = time.time()
        if not force_refresh:
            with self._lock:
                if (
                    self._telemetry_cache is not None
                    and self._telemetry_cache[0] == sig
                    and (now - self._telemetry_cache[1]) < self._telemetry_ttl_seconds
                ):
                    cached = dict(self._telemetry_cache[2])
                    cached["timestamp"] = datetime.now(timezone.utc).isoformat()
                    return cached

        with ThreadPoolExecutor(max_workers=3) as pool:
            g_fut = pool.submit(gemini.test_connection) if gemini.is_available() else None
            x_fut = pool.submit(grok.test_connection) if grok.is_available() else None
            o_fut = pool.submit(openai_p.test_connection) if openai_p.is_available() else None
            gemini_ok, gemini_msg = g_fut.result() if g_fut else (False, "Not configured")
            grok_ok, grok_msg = x_fut.result() if x_fut else (False, "Not configured")
            openai_ok, openai_msg = o_fut.result() if o_fut else (False, "Not configured")

        if openai_ok and self.openai_circuit.state == "OPEN" and self.openai_circuit.last_error:
            openai_ok = False
            openai_msg = self.openai_circuit.last_error
        if grok_ok and self.grok_circuit.state == "OPEN" and self.grok_circuit.last_error:
            grok_ok = False
            grok_msg = self.grok_circuit.last_error

        active = self.get_active_provider()
        ok_map = {
            GeminiProvider: gemini_ok,
            GrokProvider: grok_ok,
            OpenAIProvider: openai_ok,
        }
        if type(active) in ok_map and not ok_map[type(active)]:
            if gemini_ok:
                active = gemini
            elif grok_ok:
                active = grok
            elif openai_ok:
                active = openai_p
            else:
                active = OfflineMockProvider()

        payload = {
            "gemini": {
                "configured": gemini.is_available(),
                "model": gemini.model,
                "fallback_models": gemini.fallback_models,
                "connection": "SUCCESS" if gemini_ok else ("NOT CONFIGURED" if not gemini.is_available() else "FAILED"),
                "detail": gemini_msg,
                "circuit": self.gemini_circuit.get_stats(),
            },
            "grok": {
                "configured": grok.is_available(),
                "model": grok.model,
                "connection": (
                    "SUCCESS"
                    if grok_ok
                    else (
                        "NO CREDITS"
                        if grok.is_available() and "no credits" in str(grok_msg).lower()
                        else ("NOT CONFIGURED" if not grok.is_available() else "FAILED")
                    )
                ),
                "detail": grok_msg,
                "circuit": self.grok_circuit.get_stats(),
            },
            "openai": {
                "configured": openai_p.is_available(),
                "model": openai_p.model,
                "connection": (
                    "SUCCESS"
                    if openai_ok
                    else (
                        "NO CREDITS"
                        if openai_p.is_available() and "no credits" in str(openai_msg).lower()
                        else ("NOT CONFIGURED" if not openai_p.is_available() else "FAILED")
                    )
                ),
                "detail": openai_msg,
                "circuit": self.openai_circuit.get_stats(),
            },
            "active_provider": active.get_model_name(),
            "preferred_provider": self._effective_choice(),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        with self._lock:
            self._telemetry_cache = (sig, time.time(), dict(payload))
        return payload

    def generate_tool_turn(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        system_instruction: str = "",
        preferred: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = 2200,
    ) -> ToolTurnResult:
        """Executes one structured tool-calling turn with Gemini -> Grok -> OpenAI fallback."""
        primary = self.get_active_provider(preferred=preferred)
        candidates: List[Any] = []
        seen_types = set()

        for p in (primary, GeminiProvider(), GrokProvider(), OpenAIProvider(), OfflineMockProvider()):
            if p is not None and type(p).__name__ not in seen_types and p.is_available() and hasattr(p, "generate_with_tools"):
                seen_types.add(type(p).__name__)
                candidates.append(p)

        last_err: Optional[Exception] = None
        for idx, provider in enumerate(candidates):
            is_offline = isinstance(provider, OfflineMockProvider)
            try:
                return provider.generate_with_tools(
                    messages=messages,
                    tools=tools,
                    system_instruction=system_instruction,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            except Exception as exc:
                last_err = exc
                logger.warning(
                    "Tool-calling provider %s failed (fallback=%s): %s",
                    provider.get_model_name(),
                    idx + 1 < len(candidates),
                    str(exc)[:180],
                )
                if is_offline:
                    raise

        if last_err:
            raise last_err
        return self.offline.generate_with_tools(messages, tools, system_instruction, temperature, max_tokens)


# Global Provider Factory (Preserves existing interface across entire codebase)
def get_ai_provider(preferred: Optional[str] = None) -> BaseAIProvider:
    """Returns the active AI provider instance from AIProviderManager."""
    return AIProviderManager().get_active_provider(preferred=preferred)
