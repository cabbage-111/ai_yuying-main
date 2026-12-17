from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping

from .compat import END, StateGraph
from .nodes import (
    NodeDeps,
    handoff_node,
    llm_node,
    normalize_node,
    output_node,
    rag_node,
    route_node,
    safety_post_node,
    safety_pre_node,
    tools_node,
)
from .tools import ToolRegistry


@dataclass
class GraphDeps:
    llm_provider: Any
    retrieval_fn: Callable[..., Mapping[str, Any]] | None
    tool_registry: ToolRegistry
    cancel_registry: Any
    fallback_short_reply: str
    llm_route_hint: Callable[[str], str] | None = None


def _route_key(state: Mapping[str, Any]) -> str:
    route = str(state.get("route", "direct"))
    if route in {"tool_first", "rag_first", "direct", "handoff"}:
        return route
    return "direct"


def build_dialog_graph(deps: GraphDeps):
    node_deps = NodeDeps(
        llm_provider=deps.llm_provider,
        retrieval_fn=deps.retrieval_fn,
        tool_registry=deps.tool_registry,
        cancel_registry=deps.cancel_registry,
        fallback_short_reply=deps.fallback_short_reply,
        llm_route_hint=deps.llm_route_hint,
    )

    graph = StateGraph(dict)
    graph.add_node("normalize", lambda state: normalize_node(state, node_deps))
    graph.add_node("safety_pre", lambda state: safety_pre_node(state, node_deps))
    graph.add_node("route", lambda state: route_node(state, node_deps))
    graph.add_node("tools", lambda state: tools_node(state, node_deps))
    graph.add_node("rag", lambda state: rag_node(state, node_deps))
    graph.add_node("llm", lambda state: llm_node(state, node_deps))
    graph.add_node("handoff", lambda state: handoff_node(state, node_deps))
    graph.add_node("safety_post", lambda state: safety_post_node(state, node_deps))
    graph.add_node("output", lambda state: output_node(state, node_deps))

    graph.set_entry_point("normalize")
    graph.add_edge("normalize", "safety_pre")
    graph.add_edge("safety_pre", "route")
    graph.add_conditional_edges(
        "route",
        _route_key,
        {
            "tool_first": "tools",
            "rag_first": "rag",
            "direct": "llm",
            "handoff": "handoff",
            "default": "llm",
        },
    )
    graph.add_edge("tools", "safety_post")
    graph.add_edge("rag", "llm")
    graph.add_edge("llm", "safety_post")
    graph.add_edge("handoff", "safety_post")
    graph.add_edge("safety_post", "output")
    graph.add_edge("output", END)

    return graph.compile()
