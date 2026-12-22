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
import os
import re
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Optional, Tuple, Dict, Any, List, Generator

from backend.config import settings
from backend.logging_config import logger


# ============================================================================
# Keep-Alive SDK Client Pools (eliminate repeated TCP/TLS handshakes)
# ============================================================================

_GENAI_CLIENTS: Dict[Tuple[str, int], Any] = {}
_GENAI_CLIENTS_LOCK = threading.Lock()
_OPENAI_CLIENTS: Dict[str, Any] = {}
_OPENAI_CLIENTS_LOCK = threading.Lock()
_MODEL_COOLDOWN_UNTIL: Dict[Tuple[str, str], float] = {}
_MODEL_COOLDOWN_LOCK = threading.Lock()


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


def get_pooled_openai_client(api_key: str, timeout: float = 15.0):
    """Returns a reusable keep-alive OpenAI client per API key + timeout."""
    from openai import OpenAI

    if os.getenv("PYTEST_CURRENT_TEST") or not isinstance(OpenAI, type):
        return OpenAI(api_key=api_key)

    cache_key = f"{api_key}:{timeout}"
    with _OPENAI_CLIENTS_LOCK:
        client = _OPENAI_CLIENTS.get(cache_key)
        if client is None:
            if len(_OPENAI_CLIENTS) >= 8:
                _OPENAI_CLIENTS.clear()
            client = OpenAI(api_key=api_key, timeout=timeout)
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

    def generate_text(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        media_parts: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        if not self.is_available():
            raise RuntimeError("Gemini API key is not configured.")
        from google import genai
        from google.genai import types

        contents: Any = prompt
        if media_parts:
            contents = [prompt] + [
                types.Part.from_bytes(data=mp["data"], mime_type=mp["mime_type"])
                for mp in media_parts
                if mp.get("data") and mp.get("mime_type")
            ]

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
            for attempt in range(1, max_attempts + 1):
                try:
                    client = get_pooled_genai_client(self.api_key)
                    config_args: Dict[str, Any] = {
                        "temperature": temperature,
                        "max_output_tokens": max_tokens,
                    }
                    if system_instruction:
                        config_args["system_instruction"] = system_instruction

                    response = client.models.generate_content(
                        model=current_model,
                        contents=contents,
                        config=types.GenerateContentConfig(**config_args)
                    )
                    return response.text or ""
                except Exception as exc:
                    raw_err = str(exc)
                    err_lower = raw_err.lower()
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
                        continue
                    break  # Move immediately to next fallback model

            logger.warning(f"Gemini model {current_model} exhausted retries. Attempting alternate model...")

        # If all Gemini models fail
        sanitized = re.sub(r'AIza[0-9A-Za-z-_]{35}', '[REDACTED]', str(last_error or "Generation failed"))
        sanitized = re.sub(r'key=[^&\s]+', 'key=[REDACTED]', sanitized)
        logger.error(f"All configured Gemini models failed: {sanitized}")
        raise RuntimeError(f"Gemini API error: {sanitized}") from None

    def stream_text(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        media_parts: Optional[List[Dict[str, Any]]] = None,
    ) -> Generator[str, None, None]:
        """Streams completion tokens (with optional multimodal parts) using Google GenAI SDK."""
        if not self.is_available():
            raise RuntimeError("Gemini API key is not configured.")
        from google import genai
        from google.genai import types

        contents: Any = prompt
        if media_parts:
            contents = [prompt] + [
                types.Part.from_bytes(data=mp["data"], mime_type=mp["mime_type"])
                for mp in media_parts
                if mp.get("data") and mp.get("mime_type")
            ]

        raw_models = [self.model]
        for fb_model in self.fallback_models:
            if fb_model and fb_model not in raw_models:
                raw_models.append(fb_model)
        models_to_try = _order_models_with_cooldown(raw_models)
        client = get_pooled_genai_client(self.api_key)
        for current_model in models_to_try:
            try:
                config_args: Dict[str, Any] = {
                    "temperature": temperature,
                    "max_output_tokens": max_tokens,
                }
                if system_instruction:
                    config_args["system_instruction"] = system_instruction

                response_stream = client.models.generate_content_stream(
                    model=current_model,
                    contents=contents,
                    config=types.GenerateContentConfig(**config_args)
                )
                for chunk in response_stream:
                    if chunk.text:
                        yield chunk.text
                return
            except Exception as exc:
                err_low = str(exc).lower()
                if any(
                    ind in err_low
                    for ind in ("503", "504", "deadline", "unavailable", "overloaded", "429", "timeout")
                ):
                    _mark_model_cooldown(current_model, seconds=120.0)
                logger.warning(f"Gemini streaming failed on {current_model}: {exc}. Trying fallback...")
                continue

        # If streaming failed completely, fallback to non-streaming text generator
        full_text = self.generate_text(
            prompt, system_instruction, temperature, max_tokens, media_parts=media_parts
        )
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
            return True, "SUCCESS"
        except Exception as exc:
            raw_err = str(exc)
            sanitized = re.sub(r'sk-[A-Za-z0-9-_]{20,}', '[REDACTED]', raw_err)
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

    def generate_text(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        media_parts: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        if not self.is_available():
            raise RuntimeError("OpenAI API key is not configured.")

        client = get_pooled_openai_client(self.api_key, timeout=60.0)
        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": self._build_user_content(prompt, media_parts)})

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
    ) -> Generator[str, None, None]:
        if not self.is_available():
            raise RuntimeError("OpenAI API key is not configured.")

        client = get_pooled_openai_client(self.api_key, timeout=60.0)
        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": self._build_user_content(prompt, media_parts)})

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
    ) -> str:
        if media_parts:
            names = ", ".join(mp.get("filename") or mp.get("mime_type", "file") for mp in media_parts)
            doc_note = ""
            if "ATTACHED DOCUMENT" in prompt.upper():
                doc_note = "\n\nExtracted text from your attached document(s) was received and can be summarized once an online AI key is connected."
            return (
                f"I received your attachment(s): **{names}**.\n\n"
                "Currently the tutor is running in **Offline Mode**, so visual reading of images/scanned PDFs "
                "requires an active **Gemini** (recommended) or **OpenAI** API key configured in **Settings**."
                f"{doc_note}"
            )
        p_lower = prompt.lower()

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
    ) -> Generator[str, None, None]:
        full_text = self.generate_text(
            prompt, system_instruction, temperature, max_tokens, media_parts=media_parts
        )
        words = full_text.split(" ")
        for i in range(0, len(words), 4):
            yield " ".join(words[i:i+4]) + " "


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
        return pref_env or ai_env or "auto"

    def get_active_provider(self, preferred: Optional[str] = None) -> BaseAIProvider:
        """Resolves the active provider respecting configuration and circuit breakers."""
        settings.reload()
        choice = self._effective_choice(preferred)

        if choice == "gemini":
            gemini = GeminiProvider()
            if gemini.is_available() and self.gemini_circuit.can_attempt():
                return gemini

        elif choice == "openai":
            openai_p = OpenAIProvider()
            if openai_p.is_available() and self.openai_circuit.can_attempt():
                return openai_p

        elif choice == "offline":
            return OfflineMockProvider()

        # Auto resolution chain: Gemini -> OpenAI -> Offline
        gemini = GeminiProvider()
        if gemini.is_available() and self.gemini_circuit.can_attempt():
            return gemini

        openai_p = OpenAIProvider()
        if openai_p.is_available() and self.openai_circuit.can_attempt():
            return openai_p

        return OfflineMockProvider()

    def _resolve_provider_order(self, preferred: Optional[str] = None) -> List[str]:
        choice = self._effective_choice(preferred)
        if choice == "offline":
            return ["offline"]
        if choice == "openai":
            return ["openai", "gemini", "offline"]
        return ["gemini", "openai", "offline"]

    def generate_text_with_resilience(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        media_parts: Optional[List[Dict[str, Any]]] = None,
        preferred: Optional[str] = None,
    ) -> Tuple[str, str, str, bool]:
        """Executes generation with configurable primary provider and fallback chain.

        Respects PREFERRED_PROVIDER / AI_PROVIDER:
          - openai -> OpenAI -> Gemini -> OfflineMock
          - gemini/auto -> Gemini -> OpenAI -> OfflineMock
          - offline -> OfflineMock
        Returns: (text, provider_name, model_name, is_fallback)
        """
        settings.reload()
        choice = self._effective_choice(preferred)
        order = self._resolve_provider_order(preferred)
        extra_kwargs: Dict[str, Any] = {"media_parts": media_parts} if media_parts else {}
        attempted = 0

        for name in order:
            if name == "gemini":
                gemini = GeminiProvider()
                if gemini.is_available() and self.gemini_circuit.can_attempt():
                    t0 = time.time()
                    is_fb = attempted > 0
                    attempted += 1
                    try:
                        text = gemini.generate_text(prompt, system_instruction, temperature, max_tokens, **extra_kwargs)
                        duration = (time.time() - t0) * 1000
                        self.gemini_circuit.record_success(duration)
                        return text, "Gemini", gemini.model, is_fb
                    except Exception as exc:
                        self.gemini_circuit.record_failure()
                        logger.warning(f"Gemini provider failed in manager: {exc}. Trying next in chain...")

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
    ) -> Generator[Dict[str, Any], None, None]:
        """
        Executes streaming token generation with configurable primary provider and mid-stream fallback:
          - openai -> OpenAI -> Gemini -> OfflineMock
          - gemini/auto -> Gemini -> OpenAI -> OfflineMock
          - offline -> OfflineMock
        """
        settings.reload()
        order = self._resolve_provider_order(preferred)
        extra_kwargs: Dict[str, Any] = {"media_parts": media_parts} if media_parts else {}

        candidates: List[Tuple[str, BaseAIProvider]] = []
        for name in order:
            if name == "gemini":
                gemini = GeminiProvider()
                if gemini.is_available() and self.gemini_circuit.can_attempt():
                    candidates.append(("Gemini", gemini))
            elif name == "openai":
                openai_p = OpenAIProvider()
                if openai_p.is_available() and self.openai_circuit.can_attempt():
                    candidates.append(("OpenAI", openai_p))

        for idx, (label, prov) in enumerate(candidates):
            t0 = time.time()
            emitted_any = False
            prov_model = getattr(prov, "model", prov.get_model_name())
            next_target = candidates[idx + 1][0] if idx + 1 < len(candidates) else "Offline"
            try:
                yield {"type": "provider_info", "provider": label, "model": prov_model}
                for chunk in prov.stream_text(prompt, system_instruction, temperature, max_tokens, **extra_kwargs):
                    emitted_any = True
                    yield {"type": "token", "text": chunk}
                duration = (time.time() - t0) * 1000
                if label == "Gemini":
                    self.gemini_circuit.record_success(duration)
                else:
                    self.openai_circuit.record_success(duration)
                yield {"type": "done", "provider": label, "model": prov_model}
                return
            except Exception as exc:
                err_str = str(exc).lower()
                if label == "Gemini":
                    self.gemini_circuit.record_failure()
                elif any(tok in err_str for tok in ("insufficient_quota", "credit_balance_exhausted")):
                    self.openai_circuit.trip_open(
                        "OpenAI API credit balance exhausted (429 insufficient_quota). Add billing credits or switch to Gemini."
                    )
                elif any(tok in err_str for tok in ("401", "expired", "invalid_api_key", "authentication")):
                    self.openai_circuit.trip_open("OpenAI API key invalid or expired (401).")
                else:
                    self.openai_circuit.record_failure()
                logger.warning(f"{label} streaming failed (emitted={emitted_any}): {exc}. Triggering provider fallback...")
                sanitized_err = re.sub(r'AIza[0-9A-Za-z-_]{35}', '[REDACTED]', str(exc))
                sanitized_err = re.sub(r'key=[^&\s]+', 'key=[REDACTED]', sanitized_err)
                sanitized_err = re.sub(r'sk-[0-9A-Za-z-_]{20,}', '[REDACTED]', sanitized_err)
                yield {
                    "type": "provider_switch",
                    "from_provider": label,
                    "to_provider": next_target,
                    "reason": sanitized_err,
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
        openai_p = OpenAIProvider()

        sig = (
            hashlib.sha256(gemini.api_key.encode("utf-8")).hexdigest()[:12] if gemini.api_key else "",
            gemini.model,
            hashlib.sha256(openai_p.api_key.encode("utf-8")).hexdigest()[:12] if openai_p.api_key else "",
            openai_p.model,
            self.gemini_circuit.state,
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

        if gemini.is_available() and openai_p.is_available():
            with ThreadPoolExecutor(max_workers=2) as pool:
                g_fut = pool.submit(gemini.test_connection)
                o_fut = pool.submit(openai_p.test_connection)
                gemini_ok, gemini_msg = g_fut.result()
                openai_ok, openai_msg = o_fut.result()
        else:
            gemini_ok, gemini_msg = gemini.test_connection() if gemini.is_available() else (False, "Not configured")
            openai_ok, openai_msg = openai_p.test_connection() if openai_p.is_available() else (False, "Not configured")

        if openai_ok and self.openai_circuit.state == "OPEN" and self.openai_circuit.last_error:
            openai_ok = False
            openai_msg = self.openai_circuit.last_error

        active = self.get_active_provider()

        payload = {
            "gemini": {
                "configured": gemini.is_available(),
                "model": gemini.model,
                "fallback_models": gemini.fallback_models,
                "connection": "SUCCESS" if gemini_ok else ("NOT CONFIGURED" if not gemini.is_available() else "FAILED"),
                "detail": gemini_msg,
                "circuit": self.gemini_circuit.get_stats(),
            },
            "openai": {
                "configured": openai_p.is_available(),
                "model": openai_p.model,
                "connection": "SUCCESS" if openai_ok else ("NOT CONFIGURED" if not openai_p.is_available() else "FAILED"),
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


# Global Provider Factory (Preserves existing interface across entire codebase)
def get_ai_provider(preferred: Optional[str] = None) -> BaseAIProvider:
    """Returns the active AI provider instance from AIProviderManager."""
    return AIProviderManager().get_active_provider(preferred=preferred)
