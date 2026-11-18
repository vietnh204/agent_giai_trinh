"""Common schemas for Two-Stage RAG (retrieval, vectors, reranking)."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class PolicyClauseMetadata(BaseModel):
    """Metadata attached to each policy chunk for filtering."""

    model_config = ConfigDict(extra="ignore")

    policy_id: str
    version: str
    clause_id: str
    section: str = ""
    title: str = ""
    tenant_id: str
    market: str
    use_case_codes: list[str] = Field(default_factory=list)
    effective_from: datetime
    effective_to: datetime | None = None
    source_ref: str
    document_ref: str = ""
    status: str = "APPROVED"


class DocumentChunk(BaseModel):
    """A text passage ready for embedding and indexing."""

    chunk_id: str
    text: str
    source_ref: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    vector: list[float] | None = None


class RetrievalFilter(BaseModel):
    """Mandatory scope filter applied before similarity search."""

    tenant_id: str
    market: str
    use_case_code: str
    target_time: datetime | None = None
    status: str = "APPROVED"
    policy_version: str | None = None  # ghim một version; None = version mới nhất đang hiệu lực của từng policy


class ScoredChunk(BaseModel):
    """A chunk accompanied by similarity or rerank score."""

    chunk: DocumentChunk
    score: float
    stage: str = Field(default="retrieval", description="retrieval | rerank")


__all__ = [
    "PolicyClauseMetadata",
    "DocumentChunk",
    "RetrievalFilter",
    "ScoredChunk",
]
