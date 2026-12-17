"""Logging helpers that inject trace_id/call_id/session_id automatically."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict

from .context import get_trace_context


class TraceContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        context = get_trace_context()
        record.trace_id = context.trace_id
        record.call_id = context.call_id
        record.session_id = context.session_id
        return True


class TraceJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        context = get_trace_context()
        payload: Dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "trace_id": getattr(record, "trace_id", context.trace_id),
            "call_id": getattr(record, "call_id", context.call_id),
            "session_id": getattr(record, "session_id", context.session_id),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=True)


def configure_trace_logging(level: int = logging.INFO) -> logging.Logger:
    root = logging.getLogger()
    root.setLevel(level)

    for handler in root.handlers:
        handler.addFilter(TraceContextFilter())
        handler.setFormatter(TraceJsonFormatter())

    if not root.handlers:
        handler = logging.StreamHandler()
        handler.addFilter(TraceContextFilter())
        handler.setFormatter(TraceJsonFormatter())
        root.addHandler(handler)

    return root
