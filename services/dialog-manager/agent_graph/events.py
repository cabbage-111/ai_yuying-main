from __future__ import annotations

import time
import uuid
from typing import Any, Mapping


def build_event(
    *,
    source_event: Mapping[str, Any],
    event_type: str,
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "type": event_type,
        "call_id": str(source_event.get("call_id", "")),
        "event_id": str(uuid.uuid4()),
        "trace_id": str(source_event.get("trace_id", "")),
        "ts_ms": int(time.time() * 1000),
        "payload": dict(payload),
    }


def build_error_event(
    *,
    source_event: Mapping[str, Any],
    code: str,
    message: str,
    retryable: bool,
    detail: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "code": code,
        "message": message,
        "retryable": bool(retryable),
    }
    if detail:
        payload["detail"] = dict(detail)
    return build_event(source_event=source_event, event_type="error", payload=payload)


def split_deltas(text: str, *, chunk_size: int = 12) -> list[str]:
    content = (text or "").strip()
    if not content:
        return []
    return [content[i : i + chunk_size] for i in range(0, len(content), chunk_size)]
