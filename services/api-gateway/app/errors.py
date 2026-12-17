from dataclasses import dataclass
from typing import Any


HTTP_ERROR_MAP = {
    400: ("INVALID_ARGUMENT", False),
    401: ("UNAUTHENTICATED", False),
    403: ("FORBIDDEN", False),
    404: ("NOT_FOUND", False),
    409: ("CONFLICT", True),
    429: ("RATE_LIMITED", True),
    500: ("INTERNAL_ERROR", True),
    502: ("BAD_GATEWAY", True),
    503: ("UPSTREAM_UNAVAILABLE", True),
    504: ("UPSTREAM_TIMEOUT", True),
}


@dataclass
class APIError(Exception):
    status: int
    message: str
    trace_id: str
    code: str | None = None
    retryable: bool | None = None
    detail: dict[str, Any] | None = None

    def to_payload(self) -> dict[str, Any]:
        default_code, default_retryable = HTTP_ERROR_MAP.get(
            self.status, ("INTERNAL_ERROR", True)
        )
        payload: dict[str, Any] = {
            "code": self.code or default_code,
            "message": self.message,
            "retryable": self.retryable if self.retryable is not None else default_retryable,
            "trace_id": self.trace_id,
        }
        if self.detail is not None:
            payload["detail"] = self.detail
        return payload


class StoreError(Exception):
    """Base store exception."""


class NotFoundError(StoreError):
    """Resource was not found."""


class ConflictError(StoreError):
    """Resource is in a conflicting state."""


class BackendUnavailableError(StoreError):
    """Storage backend failed."""
