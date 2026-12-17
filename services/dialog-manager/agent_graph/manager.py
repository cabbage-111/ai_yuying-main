from __future__ import annotations

import os
import threading
import uuid
from typing import Any, Callable, Dict, List, Mapping, Optional

from libs.common.providers.llm import build_llm_provider_from_env

from .events import build_error_event, build_event
from .graph import GraphDeps, build_dialog_graph
from .tools import ToolRegistry

FALLBACK_SHORT_REPLY = "Sorry, I cannot respond right now. Please try again later."


class CancelTokenRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: Dict[str, threading.Event] = {}

    def get_or_create(self, token: str) -> threading.Event:
        with self._lock:
            event = self._events.get(token)
            if event is None:
                event = threading.Event()
                self._events[token] = event
            return event

    def is_canceled(self, token: str) -> bool:
        if not token:
            return False
        with self._lock:
            event = self._events.get(token)
            return bool(event and event.is_set())

    def cancel(self, token: str) -> bool:
        with self._lock:
            event = self._events.get(token)
            if event is None:
                event = threading.Event()
                self._events[token] = event
            event.set()
            return True

    def release(self, token: str) -> None:
        with self._lock:
            self._events.pop(token, None)


class DialogManager:
    def __init__(
        self,
        llm_provider=None,
        *,
        retrieval_fn: Callable[..., Mapping[str, Any]] | None = None,
        tool_registry: ToolRegistry | None = None,
        llm_route_hint: Callable[[str], str] | None = None,
        fallback_short_reply: Optional[str] = None,
    ) -> None:
        self.llm_provider = llm_provider or build_llm_provider_from_env()
        self.cancel_registry = CancelTokenRegistry()
        self.retrieval_fn = retrieval_fn
        self.tool_registry = tool_registry or ToolRegistry()
        self.llm_route_hint = llm_route_hint

        if fallback_short_reply is not None:
            self.fallback_short_reply = fallback_short_reply.strip()
        else:
            self.fallback_short_reply = os.environ.get(
                "DIALOG_MANAGER_FALLBACK_SHORT_REPLY",
                FALLBACK_SHORT_REPLY,
            ).strip()

        self._graph = build_dialog_graph(
            GraphDeps(
                llm_provider=self.llm_provider,
                retrieval_fn=self.retrieval_fn,
                tool_registry=self.tool_registry,
                cancel_registry=self.cancel_registry,
                fallback_short_reply=self.fallback_short_reply,
                llm_route_hint=self.llm_route_hint,
            )
        )

    def handle_event(self, event: Mapping[str, object]) -> List[Dict[str, object]]:
        event_type = str(event.get("type", ""))
        if event_type == "client.barge_in":
            return self._handle_barge_in(event)
        if event_type in {"asr.final", "client.text", "client.action"}:
            return self._handle_turn_event(event)
        return []

    def _handle_barge_in(self, event: Mapping[str, object]) -> List[Dict[str, object]]:
        payload = _as_dict(event.get("payload"))
        cancel_token = str(payload.get("cancel_token", "")).strip()
        if not cancel_token:
            return []

        self.cancel_registry.cancel(cancel_token)
        return [
            build_error_event(
                source_event=event,
                code="BARGE_IN_CANCELED",
                message="generation canceled by barge-in",
                retryable=False,
                detail={"cancel_token": cancel_token},
            )
        ]

    def _handle_turn_event(self, event: Mapping[str, object]) -> List[Dict[str, object]]:
        payload = _as_dict(event.get("payload"))
        utterance = self._extract_utterance(event_type=str(event.get("type", "")), payload=payload)
        if not utterance:
            return []

        turn_id = str(uuid.uuid4())
        cancel_token = _resolve_cancel_token(event, payload, turn_id)
        self.cancel_registry.get_or_create(cancel_token)

        initial_state: Dict[str, Any] = {
            "call_id": str(event.get("call_id", "")),
            "session_id": str(payload.get("session_id", "")),
            "turn_id": turn_id,
            "utterance": utterance,
            "history": list(payload.get("history", [])) if isinstance(payload.get("history"), list) else [],
            "intent": "",
            "slots": _as_dict(payload.get("slots")),
            "tool_plan": "",
            "tool_results": [],
            "retrieved_docs": [],
            "answer_text": "",
            "safety_flags": [],
            "cancel_token": cancel_token,
            "reason_code": "",
            "ui_actions": [],
            "route": "direct",
            "trace_id": str(event.get("trace_id", "")),
            "tenant_id": str(payload.get("tenant_id", "default") or "default"),
            "permission_tags": list(payload.get("permission_tags", []))
            if isinstance(payload.get("permission_tags"), list)
            else [],
            "top_k": int(payload.get("top_k", 3)) if str(payload.get("top_k", "")).isdigit() else 3,
            "events": [],
            "_source_event": dict(event),
        }

        output: List[Dict[str, object]] = [
            build_event(
                source_event=event,
                event_type="agent.state",
                payload={"state": "thinking"},
            )
        ]

        try:
            final_state = self._graph.invoke(initial_state)
            events = final_state.get("events", []) if isinstance(final_state, Mapping) else []
            output.extend([item for item in events if isinstance(item, dict)])
            return output
        except Exception as exc:
            output.append(
                build_error_event(
                    source_event=event,
                    code="INTERNAL_ERROR",
                    message=f"dialog graph execution failed: {exc}",
                    retryable=True,
                )
            )
            return output
        finally:
            self.cancel_registry.release(cancel_token)

    @staticmethod
    def _extract_utterance(*, event_type: str, payload: Mapping[str, object]) -> str:
        if event_type in {"asr.final", "client.text"}:
            return str(payload.get("text", "")).strip()
        if event_type == "client.action":
            action_id = str(payload.get("action_id", "")).strip()
            value = str(payload.get("value", "")).strip()
            label = str(payload.get("label", "")).strip()
            if label:
                return label
            return f"{action_id}:{value}".strip(":")
        return ""


def _resolve_cancel_token(
    event: Mapping[str, object],
    payload: Mapping[str, object],
    fallback_token: str,
) -> str:
    candidates = [
        payload.get("cancel_token"),
        payload.get("utterance_id"),
        event.get("event_id"),
        fallback_token,
    ]
    for item in candidates:
        token = str(item or "").strip()
        if token:
            return token
    return fallback_token


def _as_dict(value: object) -> Mapping[str, object]:
    if isinstance(value, Mapping):
        return value
    return {}
