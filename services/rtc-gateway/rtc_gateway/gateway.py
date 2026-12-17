"""Minimal RTC gateway event handling for MVP websocket contract."""

from __future__ import annotations

from dataclasses import dataclass, field
from time import time
from typing import Any, Callable, Mapping
from uuid import uuid4

CLIENT_JOIN = "client.join"
WEBRTC_OFFER = "webrtc.offer"
WEBRTC_ICE = "webrtc.ice"
CLIENT_END = "client.end"
CLIENT_BARGE_IN = "client.barge_in"
CLIENT_TEXT = "client.text"

SERVER_JOINED = "server.joined"
ERROR_EVENT = "error"

WS_PROTOCOL_ERROR = "WS_PROTOCOL_ERROR"
WS_UNAUTHORIZED = "WS_UNAUTHORIZED"
WS_SESSION_CLOSED = "WS_SESSION_CLOSED"

END_REASONS = {"user_hangup", "timeout", "handoff", "network_error", "server_error"}
SUPPORTED_CLIENT_EVENTS = {
    CLIENT_JOIN,
    WEBRTC_OFFER,
    WEBRTC_ICE,
    CLIENT_END,
    CLIENT_BARGE_IN,
    CLIENT_TEXT,
}


@dataclass
class GatewayResult:
    outgoing_events: list[dict[str, Any]] = field(default_factory=list)
    upstream_events: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class _SessionState:
    call_id: str
    session_id: str
    room_id: str
    token: str
    trace_id: str
    status: str = "active"  # active | disconnected | closed
    reconnect_count: int = 0
    connection_id: str | None = None
    reconnect_deadline_ms: int | None = None
    ended_reason: str | None = None


@dataclass
class _ProtocolError(Exception):
    code: str
    message: str
    retryable: bool = False
    detail: dict[str, Any] | None = None


class RtcGateway:
    def __init__(
        self,
        *,
        reconnect_grace_ms: int = 10_000,
        clock_ms: Callable[[], int] | None = None,
        session_id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._sessions: dict[str, _SessionState] = {}
        self._event_seq = 0
        self._reconnect_grace_ms = reconnect_grace_ms
        self._clock_ms = clock_ms or (lambda: int(time() * 1000))
        self._session_id_factory = session_id_factory or (lambda: f"s_{uuid4().hex}")

    def handle_client_event(
        self,
        raw_event: Mapping[str, Any],
        *,
        connection_id: str | None = None,
    ) -> GatewayResult:
        call_id = str(raw_event.get("call_id") or "unknown")
        trace_id = str(raw_event.get("trace_id") or "unknown")
        try:
            event = self._validate_client_event(raw_event)
            self._expire_if_needed(event["call_id"], self._clock_ms())
            event_type = event["type"]
            if event_type == CLIENT_JOIN:
                return self._handle_join(event, connection_id=connection_id)

            session = self._require_active_session(event["call_id"], connection_id)
            if event_type == WEBRTC_OFFER:
                return self._forward_to_upstream(event, session.session_id)
            if event_type == WEBRTC_ICE:
                return self._forward_to_upstream(event, session.session_id)
            if event_type == CLIENT_BARGE_IN:
                return self._forward_to_upstream(event, session.session_id)
            if event_type == CLIENT_TEXT:
                return self._forward_to_upstream(event, session.session_id)
            if event_type == CLIENT_END:
                session.status = "closed"
                session.connection_id = None
                session.reconnect_deadline_ms = None
                session.ended_reason = str(event["payload"]["reason"])
                return self._forward_to_upstream(event, session.session_id)

            raise _ProtocolError(WS_PROTOCOL_ERROR, f"unsupported type: {event_type}")
        except _ProtocolError as exc:
            return GatewayResult(
                outgoing_events=[
                    self._make_error_event(
                        call_id=call_id,
                        trace_id=trace_id,
                        code=exc.code,
                        message=exc.message,
                        retryable=exc.retryable,
                        detail=exc.detail,
                    )
                ],
                upstream_events=[],
            )

    def handle_disconnect(
        self,
        call_id: str,
        *,
        connection_id: str | None = None,
        trace_id: str | None = None,
    ) -> GatewayResult:
        session = self._sessions.get(call_id)
        if session is None or session.status == "closed":
            return GatewayResult()
        if connection_id and session.connection_id and connection_id != session.connection_id:
            return GatewayResult()

        now_ms = self._clock_ms()
        session.status = "disconnected"
        session.connection_id = None
        session.reconnect_deadline_ms = now_ms + self._reconnect_grace_ms

        return GatewayResult(
            upstream_events=[
                {
                    "type": "session.disconnected",
                    "call_id": call_id,
                    "trace_id": trace_id or session.trace_id,
                    "ts_ms": now_ms,
                    "payload": {
                        "session_id": session.session_id,
                        "reconnect_deadline_ms": session.reconnect_deadline_ms,
                    },
                }
            ]
        )

    def _handle_join(
        self,
        event: dict[str, Any],
        *,
        connection_id: str | None,
    ) -> GatewayResult:
        call_id = event["call_id"]
        payload = event["payload"]
        room_id = payload["room_id"]
        token = payload["token"]
        trace_id = event["trace_id"]

        session = self._sessions.get(call_id)
        reconnected = False
        if session is None:
            session = _SessionState(
                call_id=call_id,
                session_id=self._session_id_factory(),
                room_id=room_id,
                token=token,
                trace_id=trace_id,
                connection_id=connection_id,
            )
            self._sessions[call_id] = session
        else:
            if session.status == "closed":
                raise _ProtocolError(WS_SESSION_CLOSED, "session already closed")
            if session.room_id != room_id or session.token != token:
                raise _ProtocolError(WS_UNAUTHORIZED, "room_id or token mismatch")
            if session.status == "disconnected":
                reconnected = True
                session.reconnect_count += 1
            elif (
                connection_id
                and session.connection_id
                and connection_id != session.connection_id
            ):
                reconnected = True
                session.reconnect_count += 1
            session.status = "active"
            session.connection_id = connection_id
            session.reconnect_deadline_ms = None
            session.trace_id = trace_id

        now_ms = self._clock_ms()
        server_joined = {
            "type": SERVER_JOINED,
            "call_id": call_id,
            "event_id": self._next_event_id(),
            "trace_id": trace_id,
            "ts_ms": now_ms,
            "payload": {
                "server_ts_ms": now_ms,
                "session": {
                    "session_id": session.session_id,
                    "reconnected": reconnected,
                    "reconnect_count": session.reconnect_count,
                },
            },
        }
        upstream_event = {
            "type": "session.join",
            "call_id": call_id,
            "trace_id": trace_id,
            "ts_ms": now_ms,
            "payload": {
                "session_id": session.session_id,
                "room_id": room_id,
                "token": token,
                "reconnected": reconnected,
            },
        }
        return GatewayResult(
            outgoing_events=[server_joined],
            upstream_events=[upstream_event],
        )

    def _require_active_session(
        self,
        call_id: str,
        connection_id: str | None,
    ) -> _SessionState:
        session = self._sessions.get(call_id)
        if session is None:
            raise _ProtocolError(WS_PROTOCOL_ERROR, "session not joined")
        if session.status == "closed":
            raise _ProtocolError(WS_SESSION_CLOSED, "session already closed")
        if session.status == "disconnected":
            raise _ProtocolError(WS_SESSION_CLOSED, "session disconnected, please reconnect")
        if connection_id and session.connection_id and connection_id != session.connection_id:
            raise _ProtocolError(WS_PROTOCOL_ERROR, "stale websocket connection")
        return session

    def _forward_to_upstream(self, event: dict[str, Any], session_id: str) -> GatewayResult:
        upstream_event = {
            "type": event["type"],
            "call_id": event["call_id"],
            "session_id": session_id,
            "trace_id": event["trace_id"],
            "ts_ms": event["ts_ms"],
            "payload": dict(event["payload"]),
        }
        return GatewayResult(outgoing_events=[], upstream_events=[upstream_event])

    def _expire_if_needed(self, call_id: str, now_ms: int) -> None:
        session = self._sessions.get(call_id)
        if session is None:
            return
        if (
            session.status == "disconnected"
            and session.reconnect_deadline_ms is not None
            and now_ms > session.reconnect_deadline_ms
        ):
            session.status = "closed"
            session.reconnect_deadline_ms = None
            session.ended_reason = "network_error"

    def _validate_client_event(self, raw_event: Mapping[str, Any]) -> dict[str, Any]:
        required_fields = ("type", "call_id", "trace_id", "ts_ms", "payload")
        for field_name in required_fields:
            if field_name not in raw_event:
                raise _ProtocolError(
                    WS_PROTOCOL_ERROR, f"missing required field: {field_name}"
                )

        event_type = raw_event["type"]
        if not isinstance(event_type, str):
            raise _ProtocolError(WS_PROTOCOL_ERROR, "field type must be string")
        if event_type not in SUPPORTED_CLIENT_EVENTS:
            raise _ProtocolError(WS_PROTOCOL_ERROR, f"unsupported type: {event_type}")

        call_id = raw_event["call_id"]
        trace_id = raw_event["trace_id"]
        ts_ms = raw_event["ts_ms"]
        payload = raw_event["payload"]

        if not isinstance(call_id, str) or not call_id:
            raise _ProtocolError(WS_PROTOCOL_ERROR, "field call_id must be non-empty string")
        if not isinstance(trace_id, str) or not trace_id:
            raise _ProtocolError(WS_PROTOCOL_ERROR, "field trace_id must be non-empty string")
        if not isinstance(ts_ms, int) or ts_ms < 0:
            raise _ProtocolError(WS_PROTOCOL_ERROR, "field ts_ms must be integer >= 0")
        if not isinstance(payload, Mapping):
            raise _ProtocolError(WS_PROTOCOL_ERROR, "field payload must be object")

        normalized_payload = dict(payload)
        if event_type == CLIENT_JOIN:
            self._require_non_empty_str(normalized_payload, "room_id")
            self._require_non_empty_str(normalized_payload, "token")
        elif event_type == WEBRTC_OFFER:
            self._require_non_empty_str(normalized_payload, "sdp")
        elif event_type == WEBRTC_ICE:
            self._require_non_empty_str(normalized_payload, "candidate")
            self._require_optional_str(normalized_payload, "sdpMid")
            self._require_optional_int(normalized_payload, "sdpMLineIndex")
        elif event_type == CLIENT_END:
            reason = self._require_non_empty_str(normalized_payload, "reason")
            if reason not in END_REASONS:
                raise _ProtocolError(WS_PROTOCOL_ERROR, "field reason has invalid value")
        elif event_type == CLIENT_BARGE_IN:
            self._require_non_empty_str(normalized_payload, "cancel_token")
        elif event_type == CLIENT_TEXT:
            self._require_non_empty_str(normalized_payload, "text")

        return {
            "type": event_type,
            "call_id": call_id,
            "trace_id": trace_id,
            "ts_ms": ts_ms,
            "payload": normalized_payload,
        }

    @staticmethod
    def _require_non_empty_str(payload: Mapping[str, Any], key: str) -> str:
        value = payload.get(key)
        if not isinstance(value, str) or not value:
            raise _ProtocolError(WS_PROTOCOL_ERROR, f"field payload.{key} must be non-empty string")
        return value

    @staticmethod
    def _require_optional_str(payload: Mapping[str, Any], key: str) -> None:
        if key in payload and not isinstance(payload.get(key), str):
            raise _ProtocolError(WS_PROTOCOL_ERROR, f"field payload.{key} must be string")

    @staticmethod
    def _require_optional_int(payload: Mapping[str, Any], key: str) -> None:
        if key in payload and not isinstance(payload.get(key), int):
            raise _ProtocolError(WS_PROTOCOL_ERROR, f"field payload.{key} must be integer")

    def _make_error_event(
        self,
        *,
        call_id: str,
        trace_id: str,
        code: str,
        message: str,
        retryable: bool,
        detail: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "code": code,
            "message": message,
            "retryable": retryable,
        }
        if detail is not None:
            payload["detail"] = detail
        return {
            "type": ERROR_EVENT,
            "call_id": call_id,
            "event_id": self._next_event_id(),
            "trace_id": trace_id,
            "ts_ms": self._clock_ms(),
            "payload": payload,
        }

    def _next_event_id(self) -> str:
        self._event_seq += 1
        return f"e_{self._event_seq:06d}"
