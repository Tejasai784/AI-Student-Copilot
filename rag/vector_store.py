import json
import math
import re
import threading
from collections import Counter
from pathlib import Path
from typing import List, Dict, Any, Optional
import numpy as np
from backend.config import settings
from backend.logging_config import logger


_LEXICAL_STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "when", "at", "by",
    "for", "with", "about", "into", "through", "during", "before", "after",
    "to", "from", "up", "down", "in", "out", "on", "off", "over", "under",
    "is", "it", "its", "are", "was", "were", "be", "been", "being", "have",
    "has", "had", "do", "does", "did", "what", "which", "who", "why", "how",
    "can", "could", "should", "would", "this", "that", "these", "those",
}


def _tokenize_lexical(text: str) -> List[str]:
    if not text:
        return []
    tokens = re.findall(r"[a-z0-9_+#.-]+", text.lower())
    return [t for t in tokens if len(t) > 1 and t not in _LEXICAL_STOP_WORDS]

class LocalVectorStore:
    """
    Lightweight, fast, file-persisted vector store.
    Stores normalized vector embeddings in a .npy array and chunk metadata in JSON.
    Performs cosine similarity search using vectorized dot products.
    """
    def __init__(self, store_dir: Optional[Path] = None):
        self.store_dir = Path(store_dir) if store_dir else settings.VECTOR_STORE_PATH
        self.store_dir.mkdir(parents=True, exist_ok=True)
        self.meta_file = self.store_dir / "index_metadata.json"
        self.vectors_file = self.store_dir / "index_vectors.npy"
        
        self.metadata: List[Dict[str, Any]] = []
        self.vectors: Optional[np.ndarray] = None
        self._lock = threading.Lock()
        
        self.load()

    def load(self) -> None:
        """Loads index from disk if files exist."""
        with self._lock:
            if self.meta_file.exists() and self.vectors_file.exists():
                try:
                    with open(self.meta_file, "r", encoding="utf-8") as f:
                        self.metadata = json.load(f)
                    self.vectors = np.load(self.vectors_file)
                    logger.info(f"Loaded vector store with {len(self.metadata)} chunks from {self.store_dir}")
                except Exception as e:
                    logger.error(f"Error loading vector store from disk: {e}. Resetting index.", exc_info=True)
                    self.metadata = []
                    self.vectors = None
            else:
                self.metadata = []
                self.vectors = None

    def save(self) -> None:
        """Saves current index and metadata to disk."""
        with self._lock:
            try:
                # Write metadata atomically
                temp_meta = self.store_dir / "index_metadata.tmp"
                with open(temp_meta, "w", encoding="utf-8") as f:
                    json.dump(self.metadata, f, ensure_ascii=False, indent=2)
                temp_meta.replace(self.meta_file)

                # Write vectors
                if self.vectors is not None and len(self.vectors) > 0:
                    np.save(self.vectors_file, self.vectors)
                elif self.vectors_file.exists():
                    self.vectors_file.unlink()

            except Exception as e:
                logger.error(f"Failed to save vector store to disk: {e}", exc_info=True)
                raise

    def add_chunks(self, items: List[Dict[str, Any]]) -> int:
        """
        Adds chunks with precomputed embeddings to the index.

        Each item must contain:
        {
            "vector_id": str,
            "document_id": int,
            "subject_id": int,
            "unit_number": Optional[int],
            "topic_name": Optional[str],
            "page_number": int,
            "chunk_index": int,
            "content": str,
            "char_count": int,
            "embedding": List[float]
        }
        """
        if not items:
            return 0

        with self._lock:
            new_meta = []
            new_vecs = []

            for it in items:
                embedding = it.get("embedding")
                if embedding is None or len(embedding) == 0:
                    continue

                # Copy metadata without the raw embedding vector and record vector dimension
                meta = {k: v for k, v in it.items() if k != "embedding"}
                meta["embedding_dim"] = int(len(embedding))
                new_meta.append(meta)
                new_vecs.append(embedding)

            if not new_vecs:
                return 0

            # Handle homogeneous or heterogeneous dimensions within the incoming batch
            dims = [len(v) for v in new_vecs]
            batch_dim = max(dims)
            normed_rows = []
            for v in new_vecs:
                arr = np.array(v, dtype=np.float32).reshape(-1)
                norm = float(np.linalg.norm(arr))
                if norm > 0:
                    arr = arr / norm
                if len(arr) < batch_dim:
                    arr = np.pad(arr, (0, batch_dim - len(arr)), mode="constant")
                normed_rows.append(arr)
            new_vecs_arr = np.vstack(normed_rows).astype(np.float32)

            if self.vectors is None or len(self.vectors) == 0:
                self.vectors = new_vecs_arr
                self.metadata = new_meta
            else:
                existing_dim = self.vectors.shape[1]
                for m in self.metadata:
                    m.setdefault("embedding_dim", int(existing_dim))

                if existing_dim == batch_dim:
                    self.vectors = np.vstack([self.vectors, new_vecs_arr])
                elif existing_dim < batch_dim:
                    padded_existing = np.pad(
                        self.vectors,
                        ((0, 0), (0, batch_dim - existing_dim)),
                        mode="constant",
                    )
                    self.vectors = np.vstack([padded_existing, new_vecs_arr])
                else:
                    padded_new = np.pad(
                        new_vecs_arr,
                        ((0, 0), (0, existing_dim - batch_dim)),
                        mode="constant",
                    )
                    self.vectors = np.vstack([self.vectors, padded_new])
                self.metadata.extend(new_meta)

        self.save()
        logger.info(f"Successfully indexed {len(new_meta)} chunks into local vector store.")
        return len(new_meta)

    @staticmethod
    def _compute_lexical_scores(
        query_text: str,
        candidate_metas: List[Dict[str, Any]],
    ) -> np.ndarray:
        """Computes normalized BM25-inspired lexical similarity scores in [0.0, 1.0]."""
        n_docs = len(candidate_metas)
        if n_docs == 0 or not query_text or not query_text.strip():
            return np.zeros(n_docs, dtype=np.float32)

        q_tokens = _tokenize_lexical(query_text)
        if not q_tokens:
            return np.zeros(n_docs, dtype=np.float32)

        q_unique = list(dict.fromkeys(q_tokens))
        q_norm_phrase = " ".join(q_tokens)

        doc_tokens_list: List[List[str]] = []
        doc_freq: Counter = Counter()
        for meta in candidate_metas:
            text_blob = " ".join(
                str(x)
                for x in (
                    meta.get("document_name") or "",
                    meta.get("topic_name") or "",
                    meta.get("content") or meta.get("text") or "",
                )
                if x
            )
            toks = _tokenize_lexical(text_blob)
            doc_tokens_list.append(toks)
            tok_set = set(toks)
            for qt in q_unique:
                if qt in tok_set:
                    doc_freq[qt] += 1

        avg_dl = sum(len(t) for t in doc_tokens_list) / max(1, n_docs)
        avg_dl = max(avg_dl, 1.0)
        k1 = 1.5
        b = 0.75

        raw_scores = np.zeros(n_docs, dtype=np.float32)
        max_theoretical = 0.0
        for qt in q_unique:
            df = doc_freq[qt]
            idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
            max_theoretical += idf * (k1 + 1.0)

        for i, toks in enumerate(doc_tokens_list):
            if not toks:
                continue
            tf_counts = Counter(toks)
            dl = len(toks)
            bm25 = 0.0
            for qt in q_unique:
                tf = tf_counts.get(qt, 0)
                if tf <= 0:
                    continue
                df = doc_freq[qt]
                idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
                denom = tf + k1 * (1.0 - b + b * (dl / avg_dl))
                bm25 += idf * ((tf * (k1 + 1.0)) / max(denom, 1e-6))

            norm_score = bm25 / max(max_theoretical, 1e-6)
            joined = " ".join(toks)
            if len(q_unique) >= 2 and q_norm_phrase in joined:
                norm_score = min(1.0, norm_score + 0.2)
            raw_scores[i] = float(min(1.0, max(0.0, norm_score)))

        return raw_scores

    def search(
        self,
        query_embedding: List[float],
        top_k: int = 5,
        filter_subject_id: Optional[int] = None,
        filter_unit: Optional[int] = None,
        filter_user_id: Optional[int] = None,
        query_text: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Performs hybrid dense-cosine + BM25 lexical similarity search against indexed chunks
        with optional subject, unit, and user_id filtering. Dimension-safe across embedding models.
        """
        with self._lock:
            if self.vectors is None or len(self.vectors) == 0 or len(self.metadata) == 0:
                return []

            q_vec = np.array(query_embedding, dtype=np.float32).reshape(-1)
            q_dim = int(len(q_vec))
            q_norm = float(np.linalg.norm(q_vec))
            if q_norm > 0:
                q_vec = q_vec / q_norm

            # Filter indices based on subject_id, unit_number, and user_id
            valid_indices = []
            for idx, meta in enumerate(self.metadata):
                if filter_subject_id is not None and meta.get("subject_id") != filter_subject_id:
                    continue
                if filter_unit is not None and meta.get("unit_number") != filter_unit:
                    continue
                if filter_user_id is not None:
                    chunk_user = meta.get("user_id")
                    if chunk_user is not None and chunk_user != filter_user_id:
                        continue
                    elif chunk_user is None and filter_user_id != 1:
                        continue
                valid_indices.append(idx)

            if not valid_indices:
                return []

            store_dim = self.vectors.shape[1]
            filtered_vectors = self.vectors[valid_indices]
            candidate_metas = [self.metadata[i] for i in valid_indices]

            dense_scores = np.zeros(len(valid_indices), dtype=np.float32)
            same_dim_mask = np.array(
                [int(m.get("embedding_dim", store_dim)) == q_dim for m in candidate_metas],
                dtype=bool,
            )

            if q_dim <= store_dim and np.any(same_dim_mask):
                dense_scores[same_dim_mask] = np.dot(filtered_vectors[same_dim_mask, :q_dim], q_vec)

            if query_text and query_text.strip():
                lexical_scores = self._compute_lexical_scores(query_text, candidate_metas)
                scores = np.where(
                    same_dim_mask,
                    0.72 * np.clip(dense_scores, 0.0, 1.0) + 0.28 * lexical_scores,
                    0.65 * lexical_scores,
                )
            else:
                scores = dense_scores

            # Get top-k
            k = min(top_k, len(valid_indices))
            top_local_indices = np.argsort(-scores)[:k]

            results = []
            for loc_idx in top_local_indices:
                global_idx = valid_indices[loc_idx]
                item = dict(self.metadata[global_idx])
                item["score"] = float(round(float(scores[loc_idx]), 4))
                results.append(item)

            return results

    def hydrate_from_db(self, db_session, force: bool = False) -> int:
        """
        Restores vector index chunks from persisted SQL DocumentChunk rows when local disk
        vectors are empty (e.g., ephemeral cloud restarts).
        """
        with self._lock:
            if not force and len(self.metadata) > 0:
                return 0
            existing_ids = {m.get("vector_id") for m in self.metadata if m.get("vector_id")}

        try:
            from database.models import DocumentChunk, Document
            rows = (
                db_session.query(DocumentChunk, Document)
                .join(Document, DocumentChunk.document_id == Document.id)
                .all()
            )
        except Exception as e:
            logger.warning(f"Vector store DB hydration skipped: {e}")
            return 0

        if not rows:
            return 0

        items_to_add: List[Dict[str, Any]] = []
        missing_embed_rows = []

        for chk, doc in rows:
            if chk.vector_id in existing_ids:
                continue
            emb = None
            if getattr(chk, "embedding_json", None):
                try:
                    parsed = json.loads(chk.embedding_json)
                    if isinstance(parsed, list) and len(parsed) > 0:
                        emb = parsed
                except Exception:
                    emb = None
            if emb is not None:
                items_to_add.append({
                    "vector_id": chk.vector_id,
                    "document_id": chk.document_id,
                    "document_name": doc.filename,
                    "subject_id": chk.subject_id,
                    "unit_number": chk.unit_number,
                    "topic_name": doc.topic_name,
                    "page_number": chk.page_number,
                    "chunk_index": chk.chunk_index,
                    "content": chk.content,
                    "char_count": chk.char_count,
                    "user_id": getattr(doc, "user_id", None) or 1,
                    "embedding": emb,
                })
            else:
                missing_embed_rows.append((chk, doc))

        if missing_embed_rows:
            try:
                from rag.embeddings import LocalSemanticEmbeddingGenerator
                fallback_embedder = LocalSemanticEmbeddingGenerator()
                texts = [chk.content or "" for chk, _ in missing_embed_rows]
                vecs = fallback_embedder.embed_batch(texts)
                for (chk, doc), emb in zip(missing_embed_rows, vecs):
                    items_to_add.append({
                        "vector_id": chk.vector_id,
                        "document_id": chk.document_id,
                        "document_name": doc.filename,
                        "subject_id": chk.subject_id,
                        "unit_number": chk.unit_number,
                        "topic_name": doc.topic_name,
                        "page_number": chk.page_number,
                        "chunk_index": chk.chunk_index,
                        "content": chk.content,
                        "char_count": chk.char_count,
                        "user_id": getattr(doc, "user_id", None) or 1,
                        "embedding": emb,
                    })
            except Exception as e:
                logger.warning(f"Fallback hydration embedding failed: {e}")

        if not items_to_add:
            return 0
        return self.add_chunks(items_to_add)

    def delete_by_document_id(self, document_id: int) -> int:
        """Deletes all chunks associated with a specific document_id."""
        with self._lock:
            if not self.metadata or self.vectors is None:
                return 0

            keep_indices = [i for i, meta in enumerate(self.metadata) if meta.get("document_id") != document_id]
            removed_count = len(self.metadata) - len(keep_indices)

            if removed_count == 0:
                return 0

            if not keep_indices:
                self.metadata = []
                self.vectors = None
            else:
                self.metadata = [self.metadata[i] for i in keep_indices]
                self.vectors = self.vectors[keep_indices]

        self.save()
        logger.info(f"Removed {removed_count} chunks for document_id={document_id} from vector store.")
        return removed_count

    def count(self) -> int:
        """Returns total number of chunks currently indexed."""
        with self._lock:
            return len(self.metadata)

    def clear(self) -> None:
        """Resets the vector store."""
        with self._lock:
            self.metadata = []
            self.vectors = None
        self.save()


# Singleton instance
_vector_store_instance: Optional[LocalVectorStore] = None

def get_vector_store() -> LocalVectorStore:
    """Returns the application vector store instance."""
    global _vector_store_instance
    if _vector_store_instance is None:
        _vector_store_instance = LocalVectorStore()
    return _vector_store_instance
