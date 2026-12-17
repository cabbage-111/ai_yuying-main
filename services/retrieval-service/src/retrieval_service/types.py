from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RetrievalRequest:
    query_text: str
    tenant_id: str
    permission_tags: list[str] = field(default_factory=list)
    top_k: int = 5
    trace_id: str | None = None


@dataclass(frozen=True)
class RetrievalResultItem:
    doc_id: str
    chunk_id: str
    score: float
    tenant_id: str | None = None
    permission_tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RetrievalResponse:
    results: list[RetrievalResultItem]
    degraded: bool
    error: dict | None = None
