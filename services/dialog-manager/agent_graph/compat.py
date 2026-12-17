from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Mapping

LANGCHAIN_AVAILABLE = False
LANGGRAPH_AVAILABLE = False

try:  # pragma: no cover - optional dependency
    from langchain_core.tools import StructuredTool as _StructuredTool  # type: ignore

    LANGCHAIN_AVAILABLE = True
except Exception:  # pragma: no cover - fallback path
    _StructuredTool = None


if _StructuredTool is None:

    @dataclass
    class StructuredTool:  # pragma: no cover - exercised in no-dependency env
        name: str
        description: str
        func: Callable[..., Any]

        @classmethod
        def from_function(
            cls,
            *,
            name: str,
            description: str,
            func: Callable[..., Any],
            args_schema: Any | None = None,
        ) -> "StructuredTool":
            del args_schema
            return cls(name=name, description=description, func=func)

        def invoke(self, tool_input: Mapping[str, Any] | None = None) -> Any:
            params = dict(tool_input or {})
            return self.func(**params)

else:
    StructuredTool = _StructuredTool


try:  # pragma: no cover - optional dependency
    from langgraph.graph import END as _END
    from langgraph.graph import StateGraph as _StateGraph

    LANGGRAPH_AVAILABLE = True
except Exception:  # pragma: no cover - fallback path
    _END = "__END__"
    _StateGraph = None


if _StateGraph is None:

    END = _END

    class _CompiledGraph:
        def __init__(
            self,
            nodes: Dict[str, Callable[[dict[str, Any]], dict[str, Any] | None]],
            edges: Dict[str, str],
            conditional_edges: Dict[str, tuple[Callable[[dict[str, Any]], str], Dict[str, str]]],
            entry_point: str,
        ) -> None:
            self._nodes = nodes
            self._edges = edges
            self._conditional_edges = conditional_edges
            self._entry_point = entry_point

        def invoke(self, state: Mapping[str, Any]) -> dict[str, Any]:
            current = dict(state)
            node = self._entry_point
            while node != END:
                fn = self._nodes[node]
                update = fn(current) or {}
                current.update(update)

                if node in self._conditional_edges:
                    chooser, mapping = self._conditional_edges[node]
                    route_key = chooser(current)
                    node = mapping.get(route_key, mapping.get("default", END))
                else:
                    node = self._edges.get(node, END)
            return current

    class StateGraph:  # pragma: no cover - exercised in no-dependency env
        def __init__(self, state_type: Any) -> None:
            del state_type
            self._nodes: Dict[str, Callable[[dict[str, Any]], dict[str, Any] | None]] = {}
            self._edges: Dict[str, str] = {}
            self._conditional_edges: Dict[str, tuple[Callable[[dict[str, Any]], str], Dict[str, str]]] = {}
            self._entry_point = ""

        def add_node(self, name: str, fn: Callable[[dict[str, Any]], dict[str, Any] | None]) -> None:
            self._nodes[name] = fn

        def set_entry_point(self, name: str) -> None:
            self._entry_point = name

        def add_edge(self, start: str, end: str) -> None:
            self._edges[start] = end

        def add_conditional_edges(
            self,
            start: str,
            condition: Callable[[dict[str, Any]], str],
            mapping: Dict[str, str],
        ) -> None:
            self._conditional_edges[start] = (condition, dict(mapping))

        def compile(self) -> _CompiledGraph:
            if not self._entry_point:
                raise RuntimeError("entry point is required")
            return _CompiledGraph(
                nodes=self._nodes,
                edges=self._edges,
                conditional_edges=self._conditional_edges,
                entry_point=self._entry_point,
            )

else:
    END = _END
    StateGraph = _StateGraph
