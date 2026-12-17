from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from libs.common.providers.llm import ChatMessage, LLMGenerationCanceled, LLMStreamRequest, LLMUpstreamError

from .events import build_error_event, build_event, split_deltas
from .router import choose_route
from .safety import safety_post_process, safety_pre_check
from .tools import ToolRegistry


@dataclass
class NodeDeps:
    llm_provider: Any
    retrieval_fn: Callable[..., Mapping[str, Any]] | None
    tool_registry: ToolRegistry
    cancel_registry: Any
    fallback_short_reply: str
    llm_route_hint: Callable[[str], str] | None = None


def _source_event(state: Mapping[str, Any]) -> Mapping[str, Any]:
    source = state.get("_source_event")
    if isinstance(source, Mapping):
        return source
    return {
        "call_id": str(state.get("call_id", "")),
        "trace_id": str(state.get("trace_id", "")),
    }


def _is_canceled(state: Mapping[str, Any], deps: NodeDeps) -> bool:
    token = str(state.get("cancel_token", "")).strip()
    if not token:
        return False
    return bool(deps.cancel_registry.is_canceled(token))


def _cancel_update(state: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "reason_code": "BARGE_IN_CANCELED",
        "answer_text": "",
        "events": [
            build_error_event(
                source_event=_source_event(state),
                code="BARGE_IN_CANCELED",
                message="generation canceled by barge-in",
                retryable=False,
                detail={"cancel_token": str(state.get("cancel_token", ""))},
            )
        ],
    }


def normalize_node(state: Mapping[str, Any], deps: NodeDeps) -> dict[str, Any]:
    del deps
    utterance = str(state.get("utterance", "")).strip()
    turn_id = str(state.get("turn_id", "")).strip() or str(uuid.uuid4())
    return {
        "utterance": utterance,
        "turn_id": turn_id,
        "route": str(state.get("route", "direct") or "direct"),
        "history": list(state.get("history", [])),
        "tool_results": list(state.get("tool_results", [])),
        "retrieved_docs": list(state.get("retrieved_docs", [])),
        "ui_actions": list(state.get("ui_actions", [])),
        "events": list(state.get("events", [])),
        "reason_code": str(state.get("reason_code", "")),
    }


def safety_pre_node(state: Mapping[str, Any], deps: NodeDeps) -> dict[str, Any]:
    if _is_canceled(state, deps):
        return _cancel_update(state)

    allowed, reject_text, flag = safety_pre_check(str(state.get("utterance", "")))
    if allowed:
        return {}

    flags = list(state.get("safety_flags", []))
    if flag:
        flags.append(flag)
    return {
        "route": "direct",
        "answer_text": reject_text,
        "reason_code": "SAFETY_PRE_BLOCK",
        "safety_flags": flags,
    }


def route_node(state: Mapping[str, Any], deps: NodeDeps) -> dict[str, Any]:
    if _is_canceled(state, deps):
        return _cancel_update(state)

    if str(state.get("reason_code", "")) == "SAFETY_PRE_BLOCK":
        return {"route": "direct"}

    route = choose_route(state, llm_route_hint=deps.llm_route_hint)
    return {"route": route}


def tools_node(state: Mapping[str, Any], deps: NodeDeps) -> dict[str, Any]:
    if _is_canceled(state, deps):
        return _cancel_update(state)

    plan = deps.tool_registry.plan(str(state.get("utterance", "")))
    params: dict[str, Any]
    if plan == "order_query":
        params = {
            "order_id": str(state.get("slots", {}).get("order_id") or "AUTO-DETECT"),
            "trace_id": str(state.get("trace_id", "")),
        }
    elif plan == "handoff_request":
        params = {"reason": "user_request"}
    else:
        params = {"question": str(state.get("utterance", ""))}

    result = deps.tool_registry.invoke(plan, params)
    results = list(state.get("tool_results", []))
    results.append({"tool": plan, **result})

    if not result.get("ok", False):
        return {
            "tool_plan": plan,
            "tool_results": results,
            "reason_code": "TOOL_FAILED",
            "answer_text": deps.fallback_short_reply,
            "route": "direct",
        }

    data = result.get("data", {})
    if plan == "handoff_request":
        ui_actions = [
            {
                "action_id": "handoff_confirm",
                "label": "确认转人工",
                "kind": "button",
                "value": "handoff",
            }
        ]
        return {
            "tool_plan": plan,
            "tool_results": results,
            "route": "handoff",
            "reason_code": "HANDOFF_REQUESTED",
            "answer_text": "我可以为你转接人工客服，请确认是否继续。",
            "ui_actions": ui_actions,
        }

    if plan == "order_query":
        answer = (
            f"订单 {data.get('order_id', 'unknown')} 当前状态为 {data.get('status', 'UNKNOWN')}，"
            f"预计送达 {data.get('eta', '未知时间')}。"
        )
    else:
        answer = str(data.get("answer", "我已为你查到相关说明。"))

    return {
        "tool_plan": plan,
        "tool_results": results,
        "answer_text": answer,
        "reason_code": "TOOL_OK",
    }


def rag_node(state: Mapping[str, Any], deps: NodeDeps) -> dict[str, Any]:
    if _is_canceled(state, deps):
        return _cancel_update(state)

    if deps.retrieval_fn is None:
        flags = list(state.get("safety_flags", []))
        flags.append("rag_degraded_no_retriever")
        return {
            "reason_code": "RETRIEVAL_ERROR",
            "answer_text": deps.fallback_short_reply,
            "safety_flags": flags,
            "retrieved_docs": [],
        }

    try:
        result = deps.retrieval_fn(
            query_text=str(state.get("utterance", "")),
            tenant_id=str(state.get("tenant_id", "default")),
            permission_tags=list(state.get("permission_tags", [])),
            top_k=int(state.get("top_k", 3)),
            trace_id=str(state.get("trace_id", "")),
        )
    except Exception:
        result = {"results": [], "degraded": True, "error": {"code": "RETRIEVAL_ERROR"}}

    docs = list(result.get("results", [])) if isinstance(result, Mapping) else []
    degraded = bool(result.get("degraded", False)) if isinstance(result, Mapping) else True
    if degraded:
        flags = list(state.get("safety_flags", []))
        flags.append("rag_degraded")
        return {
            "reason_code": "RETRIEVAL_ERROR",
            "answer_text": deps.fallback_short_reply,
            "safety_flags": flags,
            "retrieved_docs": docs,
        }

    summary = "；".join(
        [
            str(item.get("chunk_id") or item.get("doc_id") or "")
            for item in docs[: int(state.get("top_k", 3))]
            if isinstance(item, Mapping)
        ]
    )
    text = f"基于知识库检索结果，我找到这些相关片段：{summary or '暂无可展示片段'}。"
    return {
        "retrieved_docs": docs,
        "answer_text": text,
        "reason_code": "RAG_OK",
    }


def llm_node(state: Mapping[str, Any], deps: NodeDeps) -> dict[str, Any]:
    if _is_canceled(state, deps):
        return _cancel_update(state)

    existing_answer = str(state.get("answer_text", "")).strip()
    route = str(state.get("route", "direct"))
    reason_code = str(state.get("reason_code", ""))

    if existing_answer and reason_code in {
        "SAFETY_PRE_BLOCK",
        "TOOL_OK",
        "TOOL_FAILED",
        "HANDOFF_REQUESTED",
        "RETRIEVAL_ERROR",
    }:
        return {}

    if route != "direct" and route != "rag_first" and existing_answer:
        return {}

    prompt = str(state.get("utterance", "")).strip()
    if route == "rag_first" and state.get("retrieved_docs"):
        prompt = f"用户问题: {prompt}\n检索结果: {state.get('retrieved_docs')}"

    if deps.llm_provider is None:
        if existing_answer:
            return {}
        return {
            "answer_text": deps.fallback_short_reply,
            "reason_code": "LLM_UPSTREAM_ERROR",
        }

    request = LLMStreamRequest(
        messages=[ChatMessage(role="user", content=prompt)],
        cancel_token=str(state.get("cancel_token", "")),
        trace_id=str(state.get("trace_id", "")),
    )
    cancel_event = deps.cancel_registry.get_or_create(str(state.get("cancel_token", "")))

    try:
        chunks: list[str] = []
        for delta in deps.llm_provider.stream_chat(request, cancel_event=cancel_event):
            if _is_canceled(state, deps):
                return _cancel_update(state)
            if delta:
                chunks.append(str(delta))
        llm_text = "".join(chunks).strip()
        if llm_text:
            return {"answer_text": llm_text, "reason_code": "LLM_OK"}
        if existing_answer:
            return {}
        return {"answer_text": deps.fallback_short_reply, "reason_code": "LLM_EMPTY"}
    except LLMGenerationCanceled:
        return _cancel_update(state)
    except LLMUpstreamError:
        if existing_answer:
            return {}
        return {
            "answer_text": deps.fallback_short_reply,
            "reason_code": "LLM_UPSTREAM_ERROR",
        }
    except Exception:
        if existing_answer:
            return {}
        return {
            "answer_text": deps.fallback_short_reply,
            "reason_code": "LLM_UPSTREAM_ERROR",
        }


def handoff_node(state: Mapping[str, Any], deps: NodeDeps) -> dict[str, Any]:
    if _is_canceled(state, deps):
        return _cancel_update(state)

    actions = list(state.get("ui_actions", []))
    if not actions:
        actions.append(
            {
                "action_id": "handoff_confirm",
                "label": "确认转人工",
                "kind": "button",
                "value": "handoff",
            }
        )
    text = str(state.get("answer_text", "")).strip() or "已为你发起转人工请求。"
    return {
        "ui_actions": actions,
        "answer_text": text,
        "reason_code": str(state.get("reason_code", "")) or "HANDOFF_REQUESTED",
    }


def safety_post_node(state: Mapping[str, Any], deps: NodeDeps) -> dict[str, Any]:
    del deps
    if str(state.get("reason_code", "")) == "BARGE_IN_CANCELED":
        return {}

    rewritten, flags = safety_post_process(str(state.get("answer_text", "")))
    if not flags:
        return {}

    safety_flags = list(state.get("safety_flags", []))
    safety_flags.extend(flags)
    next_reason = str(state.get("reason_code", ""))
    if next_reason in {"", "LLM_OK", "RAG_OK", "TOOL_OK", "LLM_EMPTY"}:
        next_reason = "SAFETY_POST_REWRITE"

    return {
        "answer_text": rewritten,
        "safety_flags": safety_flags,
        "reason_code": next_reason,
    }


def output_node(state: Mapping[str, Any], deps: NodeDeps) -> dict[str, Any]:
    source = _source_event(state)
    if str(state.get("reason_code", "")) == "BARGE_IN_CANCELED":
        return {}

    events: list[dict[str, Any]] = []
    msg_id = str(state.get("turn_id", "")).strip() or str(uuid.uuid4())
    route = str(state.get("route", "direct"))
    text = str(state.get("answer_text", "")).strip() or deps.fallback_short_reply

    if route == "handoff":
        events.append(
            build_event(
                source_event=source,
                event_type="agent.state",
                payload={"state": "handoff"},
            )
        )
        events.append(
            build_event(
                source_event=source,
                event_type="handoff.request",
                payload={
                    "reason": str(state.get("reason_code", "HANDOFF_REQUESTED")),
                    "channel_url": "https://support.example.com/handoff",
                },
            )
        )
    else:
        events.append(
            build_event(
                source_event=source,
                event_type="agent.state",
                payload={"state": "speaking", "tool_name": str(state.get("tool_plan", ""))},
            )
        )

    for delta in split_deltas(text):
        events.append(
            build_event(
                source_event=source,
                event_type="agent.text.delta",
                payload={"msg_id": msg_id, "delta": delta},
            )
        )

    events.append(
        build_event(
            source_event=source,
            event_type="agent.text.final",
            payload={"msg_id": msg_id, "text": text},
        )
    )

    actions = state.get("ui_actions", [])
    if isinstance(actions, list) and actions:
        events.append(
            build_event(
                source_event=source,
                event_type="ui.action",
                payload={
                    "message": "请选择下一步操作",
                    "actions": list(actions),
                },
            )
        )

    return {"events": events}
