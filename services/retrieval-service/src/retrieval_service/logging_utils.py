from __future__ import annotations

import logging


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s trace_id=%(trace_id)s reason=%(reason)s %(message)s",
    )


class SafeLogAdapter(logging.LoggerAdapter):
    def process(self, msg, kwargs):
        extra = kwargs.setdefault("extra", {})
        extra.setdefault("trace_id", "-")
        extra.setdefault("reason", "-")
        return msg, kwargs


def get_logger(name: str) -> SafeLogAdapter:
    return SafeLogAdapter(logging.getLogger(name), {})
