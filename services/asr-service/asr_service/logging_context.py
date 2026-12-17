"""Logging context helpers for upstream ASR calls."""

from __future__ import annotations

from typing import Any, Mapping

_UPSTREAM_ID_HEADERS = ("x-tt-logid", "x-request-id", "request-id")


def extract_upstream_request_id(headers: Mapping[str, Any] | None) -> str | None:
    """Extract provider request id such as X-Tt-Logid from response headers."""
    if not headers:
        return None
    lower_headers = {str(key).lower(): value for key, value in headers.items()}
    for header_name in _UPSTREAM_ID_HEADERS:
        value = lower_headers.get(header_name)
        if value:
            return str(value)
    return None


def build_log_context(
    *,
    trace_id: str | None = None,
    headers: Mapping[str, Any] | None = None,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build structured logging context, including upstream request id."""
    context: dict[str, Any] = {}
    if trace_id:
        context["trace_id"] = trace_id
    upstream_request_id = extract_upstream_request_id(headers)
    if upstream_request_id:
        context["upstream_request_id"] = upstream_request_id
    if extra:
        for key, value in extra.items():
            if value is not None:
                context[str(key)] = value
    return context
