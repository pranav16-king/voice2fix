"""Content-addressed intake indexes, independent of resolution memory."""

import hashlib
import json
import logging
import os
import re
from collections import defaultdict
from pathlib import Path

from qdrant_client import models
from rank_bm25 import BM25Okapi

from app.core.config import get_settings
from app.core.redact import redact_text
from app.db.models import CategoryMaster, Department, GrievanceHistory
from app.services.vector import EmbeddingProvider, deterministic_hashed_embedding, get_vector_store

HIERARCHY = json.loads(Path(__file__).with_name("hierarchy.json").read_text())
PROTECTED = {"C010", "C017", "C018", "C026", "C030"}


def policy(row, dept):
    mid, name, destination = HIERARCHY[row.category_id]
    if (
        row.category != name
        or row.responsible_department_id != destination
        or not dept
        or not dept.is_active
        or dept.department_id != destination
        or dept.department_name != row.responsible_department
        or row.sla_days < 1
        or (row.category_id in PROTECTED and not row.sensitive)
        or (row.sensitive and row.auto_resolution_allowed)
    ):
        raise ValueError("Invalid master or department")
    return {
        "main_id": mid,
        "category": name,
        "category_id": row.category_id,
        "subcategory": row.subcategory,
        "department_id": destination,
        "department": dept.department_name,
        "sla_days": row.sla_days,
        "default_priority": row.default_priority,
        "default_assignee": row.default_assignee,
        "policy_note": row.policy_note,
        "sensitive": row.sensitive,
        "identity_hiding": row.identity_hiding,
        "auto_resolution_allowed": row.auto_resolution_allowed,
        "master_version": row.master_version,
    }


def snapshot(db, rules):
    cfg = get_settings()
    leaves = {}
    for row in db.query(CategoryMaster).all():
        dept = db.get(Department, row.responsible_department_id)
        leaves[row.category_id] = policy(row, dept)
        if cfg.app_env.lower() == "production" and not operational(dept):
            raise ValueError("Operational directory required")
    if leaves.keys() != HIERARCHY.keys() or not rules.keys() <= leaves.keys():
        raise ValueError("Incomplete hierarchy")
    examples = defaultdict(list)
    # Only the documented, non-confidential development archive is eligible.
    if cfg.app_env.lower() in {"development", "test"}:
        history = db.query(GrievanceHistory).filter_by(data_origin="SYNTHETIC_ARCHIVE")
        seen = set()
        for h in history.order_by(GrievanceHistory.grievance_id):
            key = h.category_id
            if key not in leaves or leaves[key]["sensitive"] or len(examples[key]) >= 3:
                continue
            text = redact_text(h.text_scrubbed)[0]
            for place in (h.broad_location_locality, h.broad_location_taluka):
                if place:
                    text = re.sub(
                        re.escape(place), "[place]", text, flags=re.IGNORECASE
                    )
            template = re.sub(r"\s+|\d+", " ", text.casefold())
            if template not in seen:
                examples[key].append(
                    {"text": text, "origin": h.data_origin, "language": h.language}
                )
                seen.add(template)
    return {
        "leaves": leaves,
        "rules": rules,
        "examples": dict(examples),
        "model": cfg.intake_embedding_model or "local-hash-384",
        "schema": 1,
    }


def operational(dept):
    return bool(
        dept
        and dept.is_active
        and dept.is_real_contact
        and "@" in dept.contact_email
        and not dept.contact_email.strip().lower().endswith(".invalid")
        and not dept.mock_webhook_id
        and "mock" not in dept.contact_channel.lower()
    )


def version(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def documents(data):
    docs = defaultdict(str)
    for key, leaf in data["leaves"].items():
        rule = data["rules"].get(key, {})
        positive = [leaf["category"], leaf["subcategory"], rule.get("description", "")]
        for field in ("aliases", "includes", "examples"):
            positive.extend(rule.get(field, []))
        positive.extend(x["text"] for x in data["examples"].get(key, []))
        docs[key] = " ".join(positive)
        docs[leaf["main_id"]] += " " + docs[key]
    return docs


def embed(model, texts):
    if model == "local-hash-384":
        return [deterministic_hashed_embedding(t, 384) for t in texts]
    cfg = get_settings()
    api_key = (
        os.getenv("EMBEDDING_API_KEY")
        or getattr(cfg, "embedding_api_key", None)
        or cfg.intake_embedding_key
    )
    configured_model = (
        os.getenv("EMBEDDING_MODEL")
        or getattr(cfg, "embedding_model", None)
        or cfg.intake_embedding_model
    )
    if not api_key or model != configured_model:
        raise ValueError("Embedding configuration changed")
    base_url = (
        os.getenv("EMBEDDING_API_URL")
        or getattr(cfg, "embedding_api_url", None)
        or ""
    ).strip() or None
    raw_dim = (os.getenv("EMBEDDING_DIM") or "").strip()
    dim = int(raw_dim) if raw_dim.isdigit() and int(raw_dim) > 0 else int(cfg.embed_dim or 384)
    provider = EmbeddingProvider(
        provider_name="openai_compatible",
        model_name=model,
        embedding_version=f"openai:{model}:{dim}",
        dim=dim,
        is_fallback=False,
        base_url=base_url,
        api_key=api_key,
    )
    return provider.embed_batch(texts)


def build_index(data):
    store = get_vector_store()
    client = store.get_client()
    name = "intake_" + version(data)
    docs = documents(data)
    vectors = embed(data["model"], list(docs.values()))
    if not client.collection_exists(name):
        client.create_collection(
            name,
            vectors_config=models.VectorParams(
                size=len(vectors[0]), distance=models.Distance.COSINE
            ),
        )
    points = [
        models.PointStruct(
            id=store.point_id_for_case(k),
            vector=v,
            payload={"key": k, "parent": HIERARCHY[k][0] if k in HIERARCHY else k},
        )
        for k, v in zip(docs, vectors, strict=True)
    ]
    client.upsert(name, points=points, wait=True)
    if client.count(name, exact=True).count != len(docs):
        raise RuntimeError("Index count mismatch")
    for key in ("M001", "C001"):
        if not dense(client, name, vectors[list(docs).index(key)], [key]):
            raise RuntimeError("Search smoke test failed")


def dense(client, name, vector, keys):
    filt = models.Filter(
        must=[models.FieldCondition(key="key", match=models.MatchAny(any=list(keys)))]
    )
    return [
        p.payload["key"]
        for p in client.query_points(
            name, query=vector, query_filter=filt, limit=10, with_payload=True
        ).points
        if p.payload["key"] in keys
    ]


def tokens(text):
    return re.findall(r"[a-z0-9]+|[\u0900-\u097f]+", text.casefold())


class Retrieval:
    def __init__(self, data, queries):
        self.docs = documents(data)
        self.queries = list(dict.fromkeys(redact_text(q)[0] for q in queries))
        self.name = "intake_" + version(data)
        self.history = []
        try:
            self.vectors = embed(data["model"], self.queries)
        except Exception as exc:  # noqa: BLE001 - preserve full taxonomy on provider failure
            logging.getLogger(__name__).warning(
                "Embedding failed: %s", type(exc).__name__
            )
            self.vectors = None

    def rank(self, keys):
        keys = list(keys)
        bm = BM25Okapi([tokens(self.docs[k]) for k in keys])
        channels = []
        for q in self.queries:
            scores = bm.get_scores(tokens(q))
            channels.append(
                [keys[i] for i in scores.argsort()[::-1] if scores[i] > 0][:10]
            )
        try:
            if self.vectors is None:
                raise RuntimeError("Embeddings unavailable")
            client = get_vector_store().get_client()
            channels.extend([dense(client, self.name, v, keys) for v in self.vectors])
        except Exception as exc:  # noqa: BLE001 - preserve full taxonomy on provider failure
            logging.getLogger(__name__).warning(
                "Vector lookup failed: %s", type(exc).__name__
            )
            self.vectors = None
        fused = defaultdict(float)
        for channel in channels:
            for rank, key in enumerate(channel, 1):
                fused[key] += 1 / (60 + rank)
        result = sorted(fused, key=fused.get, reverse=True)[:10]
        self.history.append(
            {"channels": channels, "fused": result, "degraded": self.vectors is None}
        )
        return result
