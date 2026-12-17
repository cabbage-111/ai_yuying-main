"""Trace context helpers shared by REST and WS entrypoints."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from typing import Any, Dict, Iterator, Mapping, Optional
from uuid import uuid4


@dataclass(frozen=True)
class TraceContext:
    trace_id: str
    call_id: Optional[str] = None
    session_id: Optional[str] = None

    def to_log_fields(self) -> Dict[str, Optional[str]]:
        return {
            "trace_id": self.trace_id,
            "call_id": self.call_id,
            "session_id": self.session_id,
        }

    def to_dict(self) -> Dict[str, Optional[str]]:
        return asdict(self)


_TRACE_CONTEXT: ContextVar[TraceContext] = ContextVar(
    "trace_context",
    default=TraceContext(trace_id=""),
)


def new_trace_id() -> str:
    return uuid4().hex


def get_trace_context() -> TraceContext:
    current = _TRACE_CONTEXT.get()
    if current.trace_id:
        return current
    generated = TraceContext(trace_id=new_trace_id())
    _TRACE_CONTEXT.set(generated)
    return generated


def set_trace_context(
    trace_id: Optional[str] = None,
    call_id: Optional[str] = None,
    session_id: Optional[str] = None,
) -> TraceContext:
    current = get_trace_context()
    ctx = TraceContext(
        trace_id=trace_id or current.trace_id or new_trace_id(),
        call_id=call_id if call_id is not None else current.call_id,
        session_id=session_id if session_id is not None else current.session_id,
    )
    _TRACE_CONTEXT.set(ctx)
    return ctx


def clear_trace_context() -> None:
    _TRACE_CONTEXT.set(TraceContext(trace_id=""))


@contextmanager
def trace_context_scope(
    trace_id: Optional[str] = None,
    call_id: Optional[str] = None,
    session_id: Optional[str] = None,
) -> Iterator[TraceContext]:
    current = get_trace_context()
    next_context = TraceContext(
        trace_id=trace_id or current.trace_id or new_trace_id(),
        call_id=call_id if call_id is not None else current.call_id,
        session_id=session_id if session_id is not None else current.session_id,
    )
    token = _TRACE_CONTEXT.set(next_context)
    try:
        yield get_trace_context()
    finally:
        _TRACE_CONTEXT.reset(token)


def bind_trace_context(payload: Mapping[str, Any]) -> TraceContext:
    return set_trace_context(
        trace_id=str(payload.get("trace_id") or "") or None,
        call_id=str(payload.get("call_id") or "") or None,
        session_id=str(payload.get("session_id") or "") or None,
    )
