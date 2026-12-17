"""Factory functions for contract-aligned REST/WS errors."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from libs.common.trace import get_trace_context

from .codes import (
    ALL_ERROR_CODES,
    HTTP_STATUS_BY_CODE,
    REST_ERROR_CODES,
    RETRYABLE_BY_CODE,
    WS_ERROR_CODES,
)
from .model import ErrorEnvelope


class ErrorCodeValidationError(ValueError):
    pass


def ensure_error_code(code: str) -> str:
    if code not in ALL_ERROR_CODES:
        raise ErrorCodeValidationError(f"unknown error code: {code}")
    return code


def ensure_rest_error_code(code: str) -> str:
    validated = ensure_error_code(code)
    if validated not in REST_ERROR_CODES:
        raise ErrorCodeValidationError(f"error code {code} is not a REST error code")
    return validated


def ensure_ws_error_code(code: str) -> str:
    validated = ensure_error_code(code)
    if validated not in WS_ERROR_CODES:
        raise ErrorCodeValidationError(f"error code {code} is not a WS error code")
    return validated


def build_error_envelope(
    code: str,
    message: str,
    *,
    trace_id: Optional[str] = None,
    retryable: Optional[bool] = None,
    detail: Optional[Mapping[str, Any]] = None,
) -> ErrorEnvelope:
    validated = ensure_error_code(code)
    effective_trace_id = trace_id or get_trace_context().trace_id
    return ErrorEnvelope(
        code=validated,
        message=message,
        retryable=RETRYABLE_BY_CODE[validated] if retryable is None else retryable,
        trace_id=effective_trace_id,
        detail=detail,
    )


def build_rest_error_response(
    code: str,
    message: str,
    *,
    trace_id: Optional[str] = None,
    retryable: Optional[bool] = None,
    detail: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    ensure_rest_error_code(code)
    envelope = build_error_envelope(
        code,
        message,
        trace_id=trace_id,
        retryable=retryable,
        detail=detail,
    )
    status_code = HTTP_STATUS_BY_CODE.get(envelope.code, 500)
    return {
        "status_code": status_code,
        "body": envelope.to_dict(),
    }


def build_ws_error_event(
    code: str,
    message: str,
    *,
    event_id: str,
    call_id: Optional[str] = None,
    session_id: Optional[str] = None,
    ts_ms: Optional[int] = None,
    trace_id: Optional[str] = None,
    retryable: Optional[bool] = None,
    detail: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    ensure_ws_error_code(code)
    envelope = build_error_envelope(
        code,
        message,
        trace_id=trace_id,
        retryable=retryable,
        detail=detail,
    )

    payload: Dict[str, Any] = {
        "code": envelope.code,
        "message": envelope.message,
        "retryable": envelope.retryable,
    }
    if envelope.detail is not None:
        payload["detail"] = dict(envelope.detail)

    event = {
        "type": "error",
        "event_id": event_id,
        "trace_id": envelope.trace_id,
        "payload": payload,
    }
    if call_id is not None:
        event["call_id"] = call_id
    if session_id is not None:
        event["session_id"] = session_id
    if ts_ms is not None:
        event["ts_ms"] = ts_ms

    return event


def is_rest_error_code(code: str) -> bool:
    return code in REST_ERROR_CODES
