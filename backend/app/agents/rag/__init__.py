"""RAG Case Memory Agent (Agent 3): Semantic Precedent Retrieval, Reranking, and Verification."""

from app.core.llm import get_llm_client

from .agent import (
    build_canonical_ticket_text,
    index_attachment,
    index_ticket,
    retrieve_evidence,
    verify_index,
)

__all__ = [
    "build_canonical_ticket_text",
    "get_llm_client",
    "index_attachment",
    "index_ticket",
    "retrieve_evidence",
    "verify_index",
]
