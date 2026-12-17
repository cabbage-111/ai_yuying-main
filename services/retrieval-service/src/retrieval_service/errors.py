from __future__ import annotations

from dataclasses import dataclass

RETRIEVAL_ERROR_CODE = "RETRIEVAL_ERROR"


@dataclass(frozen=True)
class RetrievalServiceError(Exception):
    message: str
    reason: str
    retryable: bool = True

    @property
    def code(self) -> str:
        return RETRIEVAL_ERROR_CODE

    def to_envelope(self, trace_id: str | None) -> dict:
        return {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "trace_id": trace_id,
        }

    def __str__(self) -> str:
        return self.message
