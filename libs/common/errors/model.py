"""Unified error envelope for REST and WS adapters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional


@dataclass(frozen=True)
class ErrorEnvelope:
    code: str
    message: str
    retryable: bool
    trace_id: str
    detail: Optional[Mapping[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "trace_id": self.trace_id,
        }
        if self.detail is not None:
            data["detail"] = dict(self.detail)
        return data
