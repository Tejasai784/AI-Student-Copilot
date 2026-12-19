import hashlib
import math
import os
import re
import threading
from collections import OrderedDict
import numpy as np
from typing import Dict, List, Optional, Tuple
from backend.config import settings
from backend.logging_config import logger


_EMBED_QUERY_CACHE: "OrderedDict[Tuple[str, str, str, str], List[float]]" = OrderedDict()
_EMBED_CACHE_LOCK = threading.Lock()
_EMBED_CACHE_MAX_SIZE = 256

class EmbeddingGenerator:
    """Base interface for embedding generators."""
    def embed_text(self, text: str) -> List[float]:
        raise NotImplementedError

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        raise NotImplementedError


STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "else", "when", "at", "by",
    "for", "with", "about", "against", "between", "into", "through", "during",
    "before", "after", "above", "below", "to", "from", "up", "down", "in", "out",
    "on", "off", "over", "under", "again", "further", "once", "here", "there",
    "why", "how", "all", "any", "both", "each", "few", "more", "most", "other",
    "some", "such", "no", "nor", "not", "only", "own", "same", "so", "than",
    "too", "very", "can", "will", "just", "should", "now", "is", "it", "its",
    "are", "was", "were", "be", "been", "being", "have", "has", "had", "do",
    "does", "did", "of"
}

class LocalSemanticEmbeddingGenerator(EmbeddingGenerator):
    """
    High-speed, offline deterministic semantic embedding generator.
    Uses token hashing, stop-word elimination, root prefix stems, and TF-IDF weighting
    with L2 normalization to produce 1024-dimensional dense vectors.
    """
    def __init__(self, dimension: int = 1024):
        self.dimension = dimension

    def _hash_token(self, token: str) -> int:
        """Computes a deterministic 32-bit FNV-1a hash index."""
        h = 2166136261
        for char in token:
            h = (h ^ ord(char)) * 16777619
            h &= 0xFFFFFFFF
        return h % self.dimension

    def embed_text(self, text: str) -> List[float]:
        vec = np.zeros(self.dimension, dtype=np.float32)
        if not text:
            return vec.tolist()

        raw_tokens = re.findall(r'\b[a-zA-Z0-9_-]+\b', text.lower())
        tokens = [t for t in raw_tokens if t not in STOP_WORDS and len(t) > 1]
        if not tokens:
            return vec.tolist()

        # 1. Content unigrams with logarithmic length weight
        for token in tokens:
            idx = self._hash_token(token)
            weight = 1.0 + math.log(1.0 + len(token))
            vec[idx] += weight

            # Root prefix (stem approximation)
            if len(token) >= 5:
                stem_idx = self._hash_token(token[:5])
                vec[stem_idx] += 0.8

        # 2. Informative bigrams
        for i in range(len(tokens) - 1):
            bigram = f"{tokens[i]}_{tokens[i+1]}"
            idx = self._hash_token(bigram)
            vec[idx] += 2.0

        # L2 normalization so dot product == cosine similarity
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm

        return vec.tolist()

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        return [self.embed_text(t) for t in texts]


class GeminiEmbeddingGenerator(EmbeddingGenerator):
    """Gemini Embedding Generator using google-genai with deterministic local fallback."""

    def __init__(
        self,
        api_key: str,
        model: Optional[str] = None,
        fallback: Optional[EmbeddingGenerator] = None,
    ):
        self.api_key = api_key
        self.model = (
            model
            or getattr(settings, "GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
            or "gemini-embedding-001"
        )
        self._fallback = fallback or LocalSemanticEmbeddingGenerator()
        self._client = None

    def _get_client(self):
        if self._client is None:
            from models.ai_provider import get_pooled_genai_client
            self._client = get_pooled_genai_client(self.api_key)
        return self._client

    @classmethod
    def clear_cache(cls) -> None:
        with _EMBED_CACHE_LOCK:
            _EMBED_QUERY_CACHE.clear()

    @staticmethod
    def _extract_values(item) -> Optional[List[float]]:
        vals = getattr(item, "values", None)
        if vals is None and isinstance(item, dict):
            vals = item.get("values")
        if not vals:
            return None
        return [float(x) for x in vals]

    def embed_text(self, text: str) -> List[float]:
        clean = (text or "").strip()
        if not clean:
            return self._fallback.embed_text(text)

        key_sig = hashlib.sha256((self.api_key or "").encode("utf-8")).hexdigest()[:12]
        cache_key = (key_sig, self.model, os.getenv("PYTEST_CURRENT_TEST", ""), clean)
        with _EMBED_CACHE_LOCK:
            cached = _EMBED_QUERY_CACHE.get(cache_key)
            if cached is not None:
                _EMBED_QUERY_CACHE.move_to_end(cache_key)
                return list(cached)

        try:
            client = self._get_client()
            response = client.models.embed_content(
                model=self.model,
                contents=clean,
            )
            embeddings = getattr(response, "embeddings", None)
            if embeddings and len(embeddings) > 0:
                vec = self._extract_values(embeddings[0])
                if vec:
                    with _EMBED_CACHE_LOCK:
                        _EMBED_QUERY_CACHE[cache_key] = list(vec)
                        if len(_EMBED_QUERY_CACHE) > _EMBED_CACHE_MAX_SIZE:
                            _EMBED_QUERY_CACHE.popitem(last=False)
                    return vec
            single = getattr(response, "embedding", None)
            if single is not None:
                vec = self._extract_values(single)
                if vec:
                    with _EMBED_CACHE_LOCK:
                        _EMBED_QUERY_CACHE[cache_key] = list(vec)
                        if len(_EMBED_QUERY_CACHE) > _EMBED_CACHE_MAX_SIZE:
                            _EMBED_QUERY_CACHE.popitem(last=False)
                    return vec
        except Exception as e:
            logger.warning(f"Gemini embed_text failed ({e}); falling back to local embeddings.")
        return self._fallback.embed_text(text)

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        try:
            client = self._get_client()
            all_vecs: List[List[float]] = []
            batch_size = 50
            for i in range(0, len(texts), batch_size):
                batch = [((t or "").strip() or " ") for t in texts[i:i + batch_size]]
                response = client.models.embed_content(
                    model=self.model,
                    contents=batch,
                )
                embeddings = getattr(response, "embeddings", None) or []
                if len(embeddings) != len(batch):
                    raise ValueError(
                        f"Unexpected embedding count {len(embeddings)} for batch size {len(batch)}"
                    )
                for raw_text, emb_obj in zip(batch, embeddings):
                    vec = self._extract_values(emb_obj)
                    all_vecs.append(vec if vec else self._fallback.embed_text(raw_text))
            return all_vecs
        except Exception as e:
            logger.warning(f"Gemini embed_batch failed ({e}); falling back to local embeddings.")
            return self._fallback.embed_batch(texts)


class OpenAIEmbeddingGenerator(EmbeddingGenerator):
    """OpenAI API Embedding Generator with automatic fallback to local."""
    def __init__(self, api_key: str, model: str = "text-embedding-3-small"):
        self.api_key = api_key
        self.model = model
        self.fallback = LocalSemanticEmbeddingGenerator()
        try:
            from openai import OpenAI
            self.client = OpenAI(api_key=self.api_key)
        except Exception as e:
            logger.warning(f"Failed to initialize OpenAI client: {e}. Falling back to local embeddings.")
            self.client = None

    def embed_text(self, text: str) -> List[float]:
        if not self.client or not self.api_key:
            return self.fallback.embed_text(text)
        try:
            resp = self.client.embeddings.create(input=[text], model=self.model)
            return resp.data[0].embedding
        except Exception as e:
            logger.warning(f"OpenAI embedding call failed: {e}. Using local fallback.")
            return self.fallback.embed_text(text)

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        if not self.client or not self.api_key:
            return self.fallback.embed_batch(texts)
        try:
            batch_size = 64
            all_embeddings = []
            for i in range(0, len(texts), batch_size):
                batch = texts[i:i + batch_size]
                resp = self.client.embeddings.create(input=batch, model=self.model)
                all_embeddings.extend([item.embedding for item in resp.data])
            return all_embeddings
        except Exception as e:
            logger.warning(f"OpenAI batch embedding call failed: {e}. Using local fallback.")
            return self.fallback.embed_batch(texts)


def get_embedding_generator() -> EmbeddingGenerator:
    """Factory returning configured embedding generator (Gemini -> OpenAI -> local offline)."""
    if settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip():
        logger.info(
            f"Using Gemini Embedding Generator (Model: {settings.GEMINI_EMBEDDING_MODEL})"
        )
        return GeminiEmbeddingGenerator(
            api_key=settings.GEMINI_API_KEY,
            model=settings.GEMINI_EMBEDDING_MODEL,
        )
    if settings.OPENAI_API_KEY and settings.OPENAI_API_KEY.strip():
        logger.info(f"Using OpenAI Embedding Generator (Model: {settings.EMBEDDING_MODEL})")
        return OpenAIEmbeddingGenerator(api_key=settings.OPENAI_API_KEY, model=settings.EMBEDDING_MODEL)
    logger.info("Using Local Semantic Embedding Generator (Offline mode)")
    return LocalSemanticEmbeddingGenerator()
