from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping

from .compat import StructuredTool

try:  # pragma: no cover - optional dependency
    from pydantic import BaseModel, Field
except Exception:  # pragma: no cover - fallback path

    class BaseModel:  # type: ignore[no-redef]
        pass

    def Field(*args, **kwargs):  # type: ignore[no-redef]
        del args, kwargs
        return None


class OrderQueryArgs(BaseModel):
    order_id: str = Field(default="")
    trace_id: str = Field(default="")


class HandoffArgs(BaseModel):
    reason: str = Field(default="user_request")


class FAQArgs(BaseModel):
    question: str = Field(default="")


@dataclass
class ToolRegistry:
    order_query: Callable[..., Mapping[str, Any]] | None = None
    handoff_request: Callable[..., Mapping[str, Any]] | None = None
    faq_lookup: Callable[..., Mapping[str, Any]] | None = None

    def __post_init__(self) -> None:
        self._order_query = self.order_query or self._default_order_query
        self._handoff_request = self.handoff_request or self._default_handoff_request
        self._faq_lookup = self.faq_lookup or self._default_faq_lookup

        self._tools = {
            "order_query": StructuredTool.from_function(
                name="order_query",
                description="Query order status by order_id",
                func=self._order_query,
                args_schema=OrderQueryArgs,
            ),
            "handoff_request": StructuredTool.from_function(
                name="handoff_request",
                description="Request human handoff",
                func=self._handoff_request,
                args_schema=HandoffArgs,
            ),
            "faq_lookup": StructuredTool.from_function(
                name="faq_lookup",
                description="Lookup FAQ snippets",
                func=self._faq_lookup,
                args_schema=FAQArgs,
            ),
        }

    def plan(self, utterance: str) -> str:
        text = (utterance or "").lower()
        if "人工" in text or "human" in text:
            return "handoff_request"
        if "订单" in text or "order" in text or "物流" in text:
            return "order_query"
        return "faq_lookup"

    def invoke(self, name: str, params: Mapping[str, Any]) -> dict[str, Any]:
        if name not in self._tools:
            return {
                "ok": False,
                "reason_code": "TOOL_NOT_FOUND",
                "message": f"tool {name} not registered",
                "data": {},
            }

        try:
            result = self._tools[name].invoke(dict(params))
            payload = dict(result) if isinstance(result, Mapping) else {"value": result}
            return {
                "ok": True,
                "reason_code": "TOOL_OK",
                "message": "tool call success",
                "data": payload,
            }
        except Exception as exc:
            return {
                "ok": False,
                "reason_code": "TOOL_FAILED",
                "message": str(exc),
                "data": {},
            }

    @staticmethod
    def _default_order_query(order_id: str = "", trace_id: str = "") -> Mapping[str, Any]:
        return {
            "order_id": order_id or "unknown",
            "status": "IN_TRANSIT",
            "eta": "2026-02-16",
            "trace_id": trace_id,
        }

    @staticmethod
    def _default_handoff_request(reason: str = "user_request") -> Mapping[str, Any]:
        return {
            "accepted": True,
            "reason": reason,
            "channel_url": "https://support.example.com/handoff",
        }

    @staticmethod
    def _default_faq_lookup(question: str = "") -> Mapping[str, Any]:
        return {
            "question": question,
            "answer": "你可以在订单详情页查看物流与售后信息。",
        }
