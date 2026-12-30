"""Qdrant vector store wrapper (Qdrant Cloud with local persistent Qdrant fallback) and shared EmbeddingProvider."""

from __future__ import annotations

import atexit
import hashlib
import logging
import math
import os
import re
import socket
import threading
import time
import uuid
from dataclasses import dataclass
from collections.abc import Iterator
from typing import Any
from urllib.parse import urlparse

from qdrant_client import QdrantClient, models

from app.core.config import get_settings
from app.core.redact import redact_dict, redact_text

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)

_vector_store: "VectorStore | None" = None
_vector_store_lock = threading.Lock()
_cloud_retry_after: float = 0.0
_cloud_url_checked: str | None = None


def _hash_bucket_and_sign(feature: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    bucket = val % dim
    sign = 1.0 if ((val >> 63) & 1) == 0 else -1.0
    return bucket, sign


def deterministic_hashed_embedding(text: str, dim: int = 384) -> list[float]:
    """Generate a fast deterministic L2-normalized 384-dim hashed n-gram + token vector."""
    scrubbed, _ = redact_text(text or "")
    cleaned = scrubbed.lower().strip()
    vec = [0.0] * dim
    if not cleaned:
        return vec

    tokens = _TOKEN_RE.findall(cleaned)
    for tok in tokens:
        b, s = _hash_bucket_and_sign(f"w1:{tok}", dim)
        vec[b] += 2.0 * s

        # Character 3..5-grams capture morphological & transliterated variants across EN/MR/HI
        padded = f"^{tok}$"
        for n in (3, 4, 5):
            if len(padded) >= n:
                for i in range(len(padded) - n + 1):
                    gram = padded[i : i + n]
                    gb, gs = _hash_bucket_and_sign(f"c{n}:{gram}", dim)
                    vec[gb] += 1.0 * gs

    for i in range(len(tokens) - 1):
        bigram = f"{tokens[i]}_{tokens[i + 1]}"
        b, s = _hash_bucket_and_sign(f"w2:{bigram}", dim)
        vec[b] += 1.5 * s

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 1e-12:
        inv = 1.0 / norm
        vec = [round(v * inv, 7) for v in vec]
    return vec


_FALLBACK_PROVIDER_NAME = "hashed_384_lexical_fallback"


@dataclass(frozen=True)
class EmbeddingProvider:
    """Shared embedding provider contract distinguishing dense embeddings from hashed fallback."""

    provider_name: str
    model_name: str
    embedding_version: str
    dim: int
    is_fallback: bool
    base_url: str | None = None
    api_key: str | None = None

    @property
    def vector_space_family(self) -> str:
        return "hashed" if self.is_fallback else f"dense:{self.provider_name}:{self.model_name}"

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        scrubbed = [redact_text(t or "")[0] for t in texts]
        if self.provider_name == "openai_compatible":
            from openai import OpenAI

            if not self.api_key:
                raise ValueError("Embedding API key is missing.")
            kwargs: dict[str, Any] = {"api_key": self.api_key, "timeout": 10, "max_retries": 1}
            if self.base_url:
                kwargs["base_url"] = self.base_url
            with OpenAI(**kwargs) as client:
                req_kwargs: dict[str, Any] = {"model": self.model_name, "input": scrubbed}
                resp = client.embeddings.create(**req_kwargs)
            vectors = [[float(x) for x in item.embedding] for item in resp.data]
            if len(vectors) != len(scrubbed):
                raise RuntimeError("Embedding provider returned unexpected vector count.")
            for vec in vectors:
                if len(vec) != self.dim:
                    raise ValueError(
                        f"Embedding dimension mismatch for '{self.model_name}': "
                        f"got {len(vec)}, expected {self.dim}."
                    )
            return vectors
        return [deterministic_hashed_embedding(t, dim=self.dim) for t in scrubbed]

    def embed_text(self, text: str) -> list[float]:
        return self.embed_batch([text])[0]


def resolve_embedding_provider(settings: Any | None = None) -> EmbeddingProvider:
    """Resolve the active EmbeddingProvider from env vars and Settings without ever hiding fallback."""
    cfg = settings if settings is not None else get_settings()
    api_key = (
        os.getenv("EMBEDDING_API_KEY")
        or getattr(cfg, "embedding_api_key", None)
        or os.getenv("INTAKE_EMBEDDING_KEY")
        or getattr(cfg, "intake_embedding_key", None)
        or ""
    ).strip() or None
    model = (
        os.getenv("EMBEDDING_MODEL")
        or getattr(cfg, "embedding_model", None)
        or os.getenv("INTAKE_EMBEDDING_MODEL")
        or getattr(cfg, "intake_embedding_model", None)
        or ""
    ).strip() or None
    base_url = (
        os.getenv("EMBEDDING_API_URL")
        or getattr(cfg, "embedding_api_url", None)
        or ""
    ).strip() or None
    raw_dim = (os.getenv("EMBEDDING_DIM") or "").strip()
    if raw_dim.isdigit() and int(raw_dim) > 0:
        configured_dim = int(raw_dim)
    else:
        configured_dim = int(getattr(cfg, "embedding_dim", 0) or getattr(cfg, "embed_dim", 384) or 384)

    if api_key and model:
        return EmbeddingProvider(
            provider_name="openai_compatible",
            model_name=model,
            embedding_version=f"openai:{model}:{configured_dim}",
            dim=configured_dim,
            is_fallback=False,
            base_url=base_url,
            api_key=api_key,
        )

    embed_provider = (getattr(cfg, "embed_provider", None) or "hashed_384").strip().lower()
    if embed_provider == "sentence_transformers":
        st_model = "BAAI/bge-small-en-v1.5"
        return EmbeddingProvider(
            provider_name="sentence_transformers",
            model_name=st_model,
            embedding_version=f"st:{st_model}:{configured_dim}",
            dim=configured_dim,
            is_fallback=False,
        )

    return EmbeddingProvider(
        provider_name=_FALLBACK_PROVIDER_NAME,
        model_name=_FALLBACK_PROVIDER_NAME,
        embedding_version=f"hashed_{configured_dim}_lexical_fallback_v1",
        dim=configured_dim,
        is_fallback=True,
    )


def get_embedding_version(settings: Any | None = None) -> str:
    """Return active embedding_version without initializing Qdrant."""
    return resolve_embedding_provider(settings).embedding_version


def _version_family(version_str: str | None) -> str:
    val = (version_str or "").strip().lower()
    if not val:
        return ""
    if "hashed" in val or "local-hash" in val:
        return "hashed"
    return f"dense:{val}"


class VectorStore:
    """Qdrant vector memory wrapper supporting Cloud + persistent local fallback."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.embedding_provider = resolve_embedding_provider(self.settings)
        self.collection_name = self.settings.qdrant_collection
        self.dim = self.embedding_provider.dim
        self.embedding_version = self.embedding_provider.embedding_version
        self._fallback_active = self.embedding_provider.is_fallback
        self.mode = "uninitialized"
        self._client: QdrantClient | None = None
        self._client_lock = threading.Lock()
        self.active_local_path = self.settings.qdrant_local_path
        self._st_model: Any = None

    def _can_resolve_cloud(self, url: str) -> bool:
        try:
            host = urlparse(url).hostname
            if not host:
                return False
            socket.getaddrinfo(host, None)
            return True
        except Exception:
            return False

    def get_client(self) -> QdrantClient:
        global _cloud_retry_after, _cloud_url_checked
        if self._client is not None:
            return self._client
        with self._client_lock:
            if self._client is not None:
                return self._client

            cloud_url = self.settings.qdrant_url
            if cloud_url and self.settings.qdrant_api_key:
                now = time.monotonic()
                if _cloud_url_checked == cloud_url and now < _cloud_retry_after:
                    cloud_url = None
            if cloud_url and self.settings.qdrant_api_key:
                if self._can_resolve_cloud(cloud_url):
                    try:
                        cloud_client = QdrantClient(
                            url=cloud_url,
                            api_key=self.settings.qdrant_api_key,
                            timeout=3,
                        )
                        cloud_client.get_collections()
                        self._client = cloud_client
                        self.mode = "cloud"
                        logger.info("Connected to Qdrant Cloud (%s).", cloud_url)
                        return self._client
                    except Exception as exc:
                        _cloud_url_checked = cloud_url
                        _cloud_retry_after = time.monotonic() + 120.0
                        logger.warning("Qdrant Cloud unreachable (%s); falling back to local Qdrant.", exc)
                else:
                    _cloud_url_checked = cloud_url
                    _cloud_retry_after = time.monotonic() + 120.0
                    logger.warning(
                        "Qdrant Cloud DNS unreachable (%s); falling back to local Qdrant at %s.",
                        cloud_url,
                        self.settings.qdrant_local_path,
                    )

            local_path = self.settings.qdrant_local_path
            local_path.mkdir(parents=True, exist_ok=True)
            try:
                self._client = QdrantClient(path=str(local_path))
                self.active_local_path = local_path
            except Exception as exc:
                if "id_tracker" not in str(exc) and "Extra inputs are not permitted" not in str(exc):
                    raise
                # Preserve the old persistent store; newer qdrant-client versions may
                # reject its local metadata schema. Continue in a versioned sibling store.
                compatible_path = local_path.with_name(f"{local_path.name}_qdrant_v2")
                compatible_path.mkdir(parents=True, exist_ok=True)
                logger.warning(
                    "Existing local Qdrant metadata at %s is incompatible; leaving it intact and opening %s.",
                    local_path,
                    compatible_path,
                )
                self._client = QdrantClient(path=str(compatible_path))
                self.active_local_path = compatible_path
            self.mode = "local"
            return self._client

    def close(self) -> None:
        with self._client_lock:
            if self._client is not None:
                try:
                    self._client.close()
                except Exception:
                    pass
                self._client = None
            self.mode = "uninitialized"

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Compute embedding vectors using configured EmbeddingProvider with safe dimension-checked fallback."""
        vectors, _ = self._embed_batch_with_family(texts)
        return vectors

    def _embed_batch_with_family(self, texts: list[str]) -> tuple[list[list[float]], str | None]:
        if not texts:
            return [], None
        provider = self.embedding_provider
        if provider.provider_name == "sentence_transformers":
            try:
                if self._st_model is None:
                    from sentence_transformers import SentenceTransformer

                    self._st_model = SentenceTransformer(provider.model_name)
                scrubbed = [redact_text(t or "")[0] for t in texts]
                vecs = self._st_model.encode(scrubbed, normalize_embeddings=True)
                out = [[float(x) for x in v.tolist()] for v in vecs]
                if all(len(v) == self.dim for v in out):
                    self._fallback_active = False
                    return out, f"dense:{self.embedding_version.lower()}"
                raise ValueError("sentence-transformers output dimension mismatch.")
            except Exception as exc:
                if self.dim != 384:
                    raise RuntimeError(
                        f"sentence-transformers unavailable ({type(exc).__name__}) and collection dim {self.dim} != 384."
                    ) from exc
                logger.warning("sentence-transformers unavailable (%s); using %s.", exc, _FALLBACK_PROVIDER_NAME)
                self._fallback_active = True
                return [deterministic_hashed_embedding(t, dim=self.dim) for t in texts], "hashed"
        if provider.provider_name == "openai_compatible":
            try:
                out = provider.embed_batch(texts)
                self._fallback_active = False
                return out, f"dense:{self.embedding_version.lower()}"
            except Exception as exc:
                logger.warning("Dense embedding provider failed (%s); refusing silent mixed-space fallback.", type(exc).__name__)
                raise
        self._fallback_active = True
        return [deterministic_hashed_embedding(t, dim=self.dim) for t in texts], "hashed"

    def embed_text(self, text: str) -> list[float]:
        """Compute embedding vector using configured provider with honest fallback tracking."""
        return self.embed_batch([text])[0]

    def _validate_collection_compatibility(self, client: QdrantClient, name: str, active_family: str | None = None) -> None:
        """Prevent mixing hashed-384 and dense vectors or mismatched dimensions inside one collection."""
        info = client.get_collection(name)
        vectors_cfg = info.config.params.vectors
        existing_size = getattr(vectors_cfg, "size", None)
        if existing_size is not None and int(existing_size) != self.dim:
            raise ValueError(
                f"Vector dimension mismatch in collection '{name}': "
                f"collection_dim={existing_size}, provider_dim={self.dim} ({self.embedding_version}). "
                "Use a separate collection or reindex before querying/upserting."
            )
        if active_family is None:
            active_family = "hashed" if (self.embedding_provider.is_fallback or self._fallback_active) else f"dense:{self.embedding_version.lower()}"
        try:
            pts, _ = client.scroll(collection_name=name, limit=1, with_payload=True, with_vectors=False)
        except Exception:
            pts = []
        if pts:
            stored_ver = (pts[0].payload or {}).get("embedding_version")
            stored_family = _version_family(stored_ver)
            if stored_family and stored_family != active_family:
                raise ValueError(
                    f"Embedding space mismatch in collection '{name}': "
                    f"stored_version={stored_ver}, active_version={self.embedding_version}. "
                    "Hash-384 and dense vectors must never mix in one collection."
                )

    def ensure_payload_indexes(self, collection_name: str | None = None) -> None:
        """Create Qdrant payload indexes for frequently filtered metadata fields (idempotent)."""
        if self.mode == "local":
            # Local persistent Qdrant evaluates filters in-memory without index schemas.
            return
        name = collection_name or self.collection_name
        client = self.get_client()
        schema_map = {
            "category_id": models.PayloadSchemaType.KEYWORD,
            "department_id": models.PayloadSchemaType.KEYWORD,
            "normalized_locality": models.PayloadSchemaType.KEYWORD,
            "broad_location_taluka": models.PayloadSchemaType.KEYWORD,
            "status": models.PayloadSchemaType.KEYWORD,
            "data_origin": models.PayloadSchemaType.KEYWORD,
            "sensitive": models.PayloadSchemaType.BOOL,
            "sla_days": models.PayloadSchemaType.INTEGER,
        }
        for field_name, field_schema in schema_map.items():
            try:
                client.create_payload_index(
                    collection_name=name,
                    field_name=field_name,
                    field_schema=field_schema,
                )
            except Exception:
                pass

    def ensure_collection(self, collection_name: str | None = None) -> str:
        name = collection_name or self.collection_name
        client = self.get_client()
        if not client.collection_exists(name):
            client.create_collection(
                collection_name=name,
                vectors_config=models.VectorParams(size=self.dim, distance=models.Distance.COSINE),
            )
            self.ensure_payload_indexes(name)
        else:
            self._validate_collection_compatibility(client, name)
        return name

    @staticmethod
    def point_id_for_case(case_id: str) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"voice2fix:{case_id}"))

    def upsert_grievances(
        self,
        records: list[dict[str, Any]],
        *,
        collection_name: str | None = None,
        batch_size: int = 128,
    ) -> int:
        """Upsert grievance records (with PII-scrubbed payloads) into Qdrant in batches."""
        if not records:
            return 0
        name = self.ensure_collection(collection_name)
        client = self.get_client()

        total = 0
        for start in range(0, len(records), batch_size):
            batch = records[start : start + batch_size]
            points: list[models.PointStruct] = []
            for rec in batch:
                case_id = str(rec.get("case_id") or rec.get("grievance_id") or rec.get("ticket_id"))
                canonical = str(
                    rec.get("canonical_text")
                    or rec.get("text_scrubbed")
                    or rec.get("complaint_text")
                    or ""
                )
                scrubbed_text, _ = redact_text(canonical)
                vector = self.embed_text(
                    f"{rec.get('category', '')} {rec.get('subcategory', '')} {rec.get('broad_location_taluka', '')} {scrubbed_text}"
                )
                if rec.get("restricted") or rec.get("sensitive") or rec.get("identity_hiding"):
                    # Keep a searchable vector but never serve the report, address,
                    # resolution, or evidence IDs from a restricted payload.
                    rec = {k: rec[k] for k in (
                        "case_id", "grievance_id", "ticket_id", "source_type", "data_origin",
                        "category_id", "category", "subcategory", "status", "sensitive",
                        "identity_hiding", "index_revision", "embedding_version",
                    ) if k in rec}
                    rec["restricted"] = True
                    scrubbed_text = ""
                payload = redact_dict(
                    {
                        **rec,
                        "case_id": case_id,
                        "text_scrubbed": scrubbed_text,
                        "embedding_version": self.embedding_version,
                    }
                )
                for hash_key in ("index_revision", "content_hash"):
                    if hash_key in rec and rec[hash_key] is not None:
                        payload[hash_key] = rec[hash_key]
                points.append(
                    models.PointStruct(
                        id=self.point_id_for_case(case_id),
                        vector=vector,
                        payload=payload,
                    )
                )
            client.upsert(collection_name=name, points=points, wait=True)
            total += len(points)
        return total

    def upsert_grievance(self, record: dict[str, Any], *, collection_name: str | None = None) -> int:
        return self.upsert_grievances([record], collection_name=collection_name)

    def search(
        self,
        query: str,
        *,
        limit: int = 10,
        filters: dict[str, Any] | None = None,
        case_ids: list[str] | None = None,
        score_threshold: float | None = None,
        collection_name: str | None = None,
    ) -> list[dict[str, Any]]:
        """Query Qdrant collection using cosine similarity and optional metadata filters."""
        name = collection_name or self.collection_name
        client = self.get_client()
        q_vec = self.embed_text(query)
        self.ensure_collection(name)

        return self._query_vector(client, name, q_vec, limit, filters, case_ids, score_threshold)

    def search_existing_collections(
        self, query: str, targets: list[tuple[str, int]]
    ) -> Iterator[tuple[str, list[dict[str, Any]]]]:
        """Embed once and yield results in order, skipping absent collections."""
        client = self.get_client()
        query_vector = None
        family = None
        for name, limit in targets:
            if not client.collection_exists(name):
                continue
            if query_vector is None:
                vectors, family = self._embed_batch_with_family([query])
                query_vector = vectors[0]
            self._validate_collection_compatibility(client, name, family)
            yield name, self._query_vector(client, name, query_vector, limit)

    def _query_vector(
        self, client: QdrantClient, name: str, q_vec: list[float], limit: int,
        filters: dict[str, Any] | None = None, case_ids: list[str] | None = None,
        score_threshold: float | None = None,
    ) -> list[dict[str, Any]]:
        conditions: list[models.Condition] = []
        if case_ids is not None:
            if not case_ids:
                return []
            conditions.append(models.HasIdCondition(has_id=[self.point_id_for_case(key) for key in case_ids]))
        if filters:
            for key, val in filters.items():
                if val is None or val == "":
                    continue
                conditions.append(models.FieldCondition(key=key, match=models.MatchValue(value=val)))
        q_filter = models.Filter(must=conditions) if conditions else None

        response = client.query_points(
            collection_name=name,
            query=q_vec,
            query_filter=q_filter,
            limit=limit,
            with_payload=True,
            score_threshold=score_threshold,
        )
        hits: list[dict[str, Any]] = []
        for point in response.points:
            payload = dict(point.payload or {})
            hits.append(
                {
                    "id": str(point.id),
                    "score": round(float(point.score), 6),
                    "case_id": payload.get("case_id") or payload.get("grievance_id"),
                    "payload": payload,
                }
            )
        return hits

    def count(self, collection_name: str | None = None) -> int:
        name = self.ensure_collection(collection_name)
        client = self.get_client()
        return int(client.count(collection_name=name, exact=True).count)

    def status(self, collection_name: str | None = None) -> dict[str, Any]:
        name = self.ensure_collection(collection_name)
        points = self.count(name)
        return {
            "vector_db": "qdrant",
            "mode": self.mode,
            "collection": name,
            "points_count": points,
            "embed_provider": self.settings.embed_provider,
            "provider_name": self.embedding_provider.provider_name,
            "embedding_model": self.embedding_provider.model_name,
            "embedding_version": self.embedding_version,
            "fallback_active": bool(self.embedding_provider.is_fallback or self._fallback_active),
            "embed_dim": self.dim,
            "local_path": str(self.active_local_path),
        }


def get_vector_store() -> VectorStore:
    """Return singleton VectorStore instance."""
    global _vector_store
    if _vector_store is None:
        with _vector_store_lock:
            if _vector_store is None:
                _vector_store = VectorStore()
    return _vector_store


def reset_vector_store_for_tests() -> None:
    """Close and reset singleton VectorStore (used by test fixtures)."""
    global _vector_store
    with _vector_store_lock:
        if _vector_store is not None:
            _vector_store.close()
        _vector_store = None


atexit.register(reset_vector_store_for_tests)
