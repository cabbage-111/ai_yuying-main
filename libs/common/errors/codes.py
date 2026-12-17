"""Canonical error code lists copied from libs/contracts/error-codes.md."""

from __future__ import annotations

from typing import FrozenSet


REST_ERROR_CODES: FrozenSet[str] = frozenset(
    {
        "INVALID_ARGUMENT",
        "UNAUTHENTICATED",
        "FORBIDDEN",
        "NOT_FOUND",
        "CONFLICT",
        "RATE_LIMITED",
        "INTERNAL_ERROR",
        "BAD_GATEWAY",
        "UPSTREAM_UNAVAILABLE",
        "UPSTREAM_TIMEOUT",
    }
)

WS_ERROR_CODES: FrozenSet[str] = frozenset(
    {
        "WS_PROTOCOL_ERROR",
        "WS_UNAUTHORIZED",
        "WS_SESSION_CLOSED",
        "ASR_UPSTREAM_ERROR",
        "TTS_UPSTREAM_ERROR",
        "LLM_UPSTREAM_ERROR",
        "RETRIEVAL_ERROR",
        "BARGE_IN_CANCELED",
    }
)

ALL_ERROR_CODES: FrozenSet[str] = REST_ERROR_CODES | WS_ERROR_CODES


HTTP_STATUS_BY_CODE = {
    "INVALID_ARGUMENT": 400,
    "UNAUTHENTICATED": 401,
    "FORBIDDEN": 403,
    "NOT_FOUND": 404,
    "CONFLICT": 409,
    "RATE_LIMITED": 429,
    "INTERNAL_ERROR": 500,
    "BAD_GATEWAY": 502,
    "UPSTREAM_UNAVAILABLE": 503,
    "UPSTREAM_TIMEOUT": 504,
}


RETRYABLE_BY_CODE = {
    "INVALID_ARGUMENT": False,
    "UNAUTHENTICATED": False,
    "FORBIDDEN": False,
    "NOT_FOUND": False,
    "CONFLICT": True,
    "RATE_LIMITED": True,
    "INTERNAL_ERROR": True,
    "BAD_GATEWAY": True,
    "UPSTREAM_UNAVAILABLE": True,
    "UPSTREAM_TIMEOUT": True,
    "WS_PROTOCOL_ERROR": False,
    "WS_UNAUTHORIZED": False,
    "WS_SESSION_CLOSED": False,
    "ASR_UPSTREAM_ERROR": True,
    "TTS_UPSTREAM_ERROR": True,
    "LLM_UPSTREAM_ERROR": True,
    "RETRIEVAL_ERROR": True,
    "BARGE_IN_CANCELED": False,
}
