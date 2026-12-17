from __future__ import annotations

from typing import Callable, Mapping

ROUTES = {"tool_first", "rag_first", "direct", "handoff"}


def choose_route(
    state: Mapping[str, object],
    *,
    llm_route_hint: Callable[[str], str] | None = None,
) -> str:
    utterance = str(state.get("utterance", "")).strip().lower()

    handoff_keywords = ["人工", "human", "客服", "agent"]
    if any(token in utterance for token in handoff_keywords):
        return "handoff"

    tool_keywords = ["订单", "order", "物流", "运单", "退款进度"]
    if any(token in utterance for token in tool_keywords):
        return "tool_first"

    rag_keywords = ["faq", "政策", "规则", "说明", "退货", "refund", "开票"]
    if any(token in utterance for token in rag_keywords):
        return "rag_first"

    if llm_route_hint is not None:
        try:
            route = str(llm_route_hint(utterance)).strip().lower()
        except Exception:
            route = ""
        if route in ROUTES:
            return route

    return "direct"
