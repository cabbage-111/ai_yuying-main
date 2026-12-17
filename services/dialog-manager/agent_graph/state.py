from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Mapping

try:  # pragma: no cover - optional dependency
    from pydantic import BaseModel, Field

    PYDANTIC_AVAILABLE = True
except Exception:  # pragma: no cover - fallback path
    BaseModel = object  # type: ignore[assignment]
    Field = None  # type: ignore[assignment]
    PYDANTIC_AVAILABLE = False


if PYDANTIC_AVAILABLE:

    class AgentState(BaseModel):
        call_id: str = ""
        session_id: str = ""
        turn_id: str = ""
        utterance: str = ""
        history: list[dict[str, Any]] = Field(default_factory=list)
        intent: str = ""
        slots: dict[str, Any] = Field(default_factory=dict)
        tool_plan: str = ""
        tool_results: list[dict[str, Any]] = Field(default_factory=list)
        retrieved_docs: list[dict[str, Any]] = Field(default_factory=list)
        answer_text: str = ""
        safety_flags: list[str] = Field(default_factory=list)
        cancel_token: str = ""
        reason_code: str = ""
        ui_actions: list[dict[str, Any]] = Field(default_factory=list)
        route: str = "direct"
        trace_id: str = ""
        tenant_id: str = "default"
        permission_tags: list[str] = Field(default_factory=list)
        top_k: int = 3
        events: list[dict[str, Any]] = Field(default_factory=list)

        def to_dict(self) -> dict[str, Any]:
            return self.model_dump()

        @classmethod
        def from_mapping(cls, value: Mapping[str, Any]) -> "AgentState":
            return cls.model_validate(dict(value))

else:

    @dataclass
    class AgentState:
        call_id: str = ""
        session_id: str = ""
        turn_id: str = ""
        utterance: str = ""
        history: list[dict[str, Any]] = field(default_factory=list)
        intent: str = ""
        slots: dict[str, Any] = field(default_factory=dict)
        tool_plan: str = ""
        tool_results: list[dict[str, Any]] = field(default_factory=list)
        retrieved_docs: list[dict[str, Any]] = field(default_factory=list)
        answer_text: str = ""
        safety_flags: list[str] = field(default_factory=list)
        cancel_token: str = ""
        reason_code: str = ""
        ui_actions: list[dict[str, Any]] = field(default_factory=list)
        route: str = "direct"
        trace_id: str = ""
        tenant_id: str = "default"
        permission_tags: list[str] = field(default_factory=list)
        top_k: int = 3
        events: list[dict[str, Any]] = field(default_factory=list)

        def to_dict(self) -> dict[str, Any]:
            return asdict(self)

        @classmethod
        def from_mapping(cls, value: Mapping[str, Any]) -> "AgentState":
            return cls(**dict(value))


def ensure_state(value: Mapping[str, Any] | AgentState) -> AgentState:
    if isinstance(value, AgentState):
        return value
    return AgentState.from_mapping(value)
