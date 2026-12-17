"""Error model for ASR upstream failures."""

from __future__ import annotations

from dataclasses import dataclass, field

ASR_UPSTREAM_ERROR = "ASR_UPSTREAM_ERROR"

_TIMEOUT_CLASS_NAMES = {
    "TimeoutError",
    "ReadTimeout",
    "ConnectTimeout",
    "WriteTimeout",
}


def is_timeout_exception(exc: BaseException) -> bool:
    """Return True when an exception should be treated as timeout."""
    if isinstance(exc, TimeoutError):
        return True
    class_name = exc.__class__.__name__
    if class_name in _TIMEOUT_CLASS_NAMES:
        return True
    return "timed out" in str(exc).lower()


@dataclass(frozen=True)
class AsrServiceError(Exception):
    """Normalized ASR service error for upstream/provider failures."""

    code: str = ASR_UPSTREAM_ERROR
    message: str = "ASR provider request failed"
    retryable: bool = True
    upstream_request_id: str | None = None
    cause: Exception | None = field(default=None, repr=False, compare=False)

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


def map_upstream_exception(
    exc: BaseException,
    *,
    upstream_request_id: str | None = None,
) -> AsrServiceError:
    """Map timeout/exception to unified ASR_UPSTREAM_ERROR."""
    if is_timeout_exception(exc):
        message = "asr upstream timeout"
    else:
        message = str(exc) or "asr provider request failed"
    wrapped_exc = exc if isinstance(exc, Exception) else None
    return AsrServiceError(
        code=ASR_UPSTREAM_ERROR,
        message=message,
        retryable=True,
        upstream_request_id=upstream_request_id,
        cause=wrapped_exc,
    )
