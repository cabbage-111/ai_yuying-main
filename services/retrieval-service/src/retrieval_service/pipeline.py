from __future__ import annotations

from dataclasses import dataclass

from embedding_provider import EmbeddingError, EmbeddingProvider, EmbeddingRequest

from .errors import RetrievalServiceError
from .logging_utils import get_logger
from .milvus_client import MilvusUnavailableError
from .milvus_repository import MilvusRepository
from .types import RetrievalRequest, RetrievalResponse


@dataclass
class RetrievalPipeline:
    embedding_provider: EmbeddingProvider
    milvus_repository: MilvusRepository

    def __post_init__(self) -> None:
        self._logger = get_logger(__name__)

    def retrieve(self, request: RetrievalRequest) -> RetrievalResponse:
        try:
            vectors = self.embedding_provider.embed(
                EmbeddingRequest(texts=[request.query_text], trace_id=request.trace_id)
            )
        except EmbeddingError as exc:
            error = RetrievalServiceError(
                message="embedding failed",
                reason=exc.reason,
                retryable=exc.retryable,
            )
            self._logger.error(
                "embedding step failed",
                extra={"trace_id": request.trace_id or "-", "reason": exc.reason},
            )
            return RetrievalResponse(results=[], degraded=True, error=error.to_envelope(request.trace_id))

        if not vectors:
            error = RetrievalServiceError(
                message="embedding returned empty vector",
                reason="embedding_empty",
                retryable=False,
            )
            self._logger.error(
                "embedding returned empty vector",
                extra={"trace_id": request.trace_id or "-", "reason": "embedding_empty"},
            )
            return RetrievalResponse(results=[], degraded=True, error=error.to_envelope(request.trace_id))

        try:
            items = self.milvus_repository.search(
                vector=vectors[0],
                tenant_id=request.tenant_id,
                permission_tags=request.permission_tags,
                top_k=request.top_k,
            )
        except MilvusUnavailableError as exc:
            error = RetrievalServiceError(
                message="milvus unavailable",
                reason="milvus_unavailable",
                retryable=True,
            )
            self._logger.error(
                "milvus unavailable, returning degrade response",
                extra={"trace_id": request.trace_id or "-", "reason": str(exc)},
            )
            return RetrievalResponse(results=[], degraded=True, error=error.to_envelope(request.trace_id))

        return RetrievalResponse(results=items, degraded=False, error=None)
