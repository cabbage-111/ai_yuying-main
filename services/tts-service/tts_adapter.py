from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock
from typing import Any, Callable, Iterable, Iterator, Optional, Protocol
import time
import uuid

TTS_UPSTREAM_ERROR = "TTS_UPSTREAM_ERROR"


def _now_ms() -> int:
    return int(time.time() * 1000)


def _new_event_id() -> str:
    return str(uuid.uuid4())


@dataclass(frozen=True)
class TTSRequest:
    call_id: str
    trace_id: str
    msg_id: str
    text: str
    voice: str = "default"
    cancel_token: Optional[str] = None


@dataclass(frozen=True)
class ErrorEnvelope:
    code: str
    message: str
    retryable: bool
    detail: dict[str, Any] = field(default_factory=dict)


class UpstreamTTSProviderError(Exception):
    def __init__(self, message: str, provider_request_id: Optional[str] = None):
        super().__init__(message)
        self.provider_request_id = provider_request_id


class CancelTokenRegistry:
    """In-memory cancel token registry for barge-in interruption."""

    def __init__(self) -> None:
        self._cancelled: set[str] = set()
        self._lock = Lock()

    def cancel(self, cancel_token: str) -> None:
        with self._lock:
            self._cancelled.add(cancel_token)

    def is_cancelled(self, cancel_token: Optional[str]) -> bool:
        if not cancel_token:
            return False
        with self._lock:
            return cancel_token in self._cancelled


class TTSProvider(Protocol):
    def synthesize_stream(
        self,
        *,
        text: str,
        voice: str,
        cancel_check: Callable[[], bool],
    ) -> Iterable[bytes]:
        ...


def map_to_tts_upstream_error(exc: Exception) -> ErrorEnvelope:
    provider_request_id = getattr(exc, "provider_request_id", None)
    detail: dict[str, Any] = {}
    if provider_request_id:
        detail["provider_request_id"] = provider_request_id

    message = str(exc).strip() or "TTS provider request failed"
    return ErrorEnvelope(
        code=TTS_UPSTREAM_ERROR,
        message=message,
        retryable=True,
        detail=detail,
    )


class TTSService:
    def __init__(self, provider: TTSProvider):
        self._provider = provider

    def stream_events(
        self,
        request: TTSRequest,
        cancel_registry: Optional[CancelTokenRegistry] = None,
    ) -> Iterator[dict[str, Any]]:
        """Emit WS events for a single TTS attempt.

        Always emits `tts.start` and `tts.end`. On upstream failure, emits
        normalized `error` + `agent.text.final` fallback instead of raising.
        """
        registry = cancel_registry or CancelTokenRegistry()

        yield self._event(
            event_type="tts.start",
            call_id=request.call_id,
            trace_id=request.trace_id,
            payload={"msg_id": request.msg_id},
        )

        try:
            if registry.is_cancelled(request.cancel_token):
                return

            for _chunk in self._provider.synthesize_stream(
                text=request.text,
                voice=request.voice,
                cancel_check=lambda: registry.is_cancelled(request.cancel_token),
            ):
                if registry.is_cancelled(request.cancel_token):
                    break
                # Audio chunk forwarding is handled by rtc-gateway in MVP.
        except Exception as exc:  # noqa: BLE001
            mapped = map_to_tts_upstream_error(exc)
            yield self._event(
                event_type="error",
                call_id=request.call_id,
                trace_id=request.trace_id,
                payload={
                    "code": mapped.code,
                    "message": mapped.message,
                    "retryable": mapped.retryable,
                    "detail": mapped.detail,
                },
            )
            # Degrade to text reply so the session keeps progressing.
            yield self._event(
                event_type="agent.text.final",
                call_id=request.call_id,
                trace_id=request.trace_id,
                payload={"msg_id": request.msg_id, "text": request.text},
            )
        finally:
            yield self._event(
                event_type="tts.end",
                call_id=request.call_id,
                trace_id=request.trace_id,
                payload={"msg_id": request.msg_id},
            )

    @staticmethod
    def _event(
        *,
        event_type: str,
        call_id: str,
        trace_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        event: dict[str, Any] = {
            "type": event_type,
            "call_id": call_id,
            "trace_id": trace_id,
            "ts_ms": _now_ms(),
            "payload": payload,
        }
        if event_type in {"tts.start", "tts.end", "agent.text.final", "error"}:
            event["event_id"] = _new_event_id()
        return event
