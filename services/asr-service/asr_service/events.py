"""Normalize provider ASR messages into project event schema."""

from __future__ import annotations

from typing import Any, Callable, Mapping
from uuid import uuid4

ASR_PARTIAL = "asr.partial"
ASR_FINAL = "asr.final"


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _get_text(raw_message: Mapping[str, Any]) -> str:
    for key in ("text", "transcript", "utterance", "result"):
        if key in raw_message:
            return _as_text(raw_message.get(key))
    return ""


def _get_stability(raw_message: Mapping[str, Any], *, is_final: bool) -> float:
    raw_stability = raw_message.get("stability")
    if raw_stability is None:
        raw_stability = raw_message.get("confidence")
    if raw_stability is None:
        return 1.0 if is_final else 0.0
    try:
        value = float(raw_stability)
    except (TypeError, ValueError):
        return 1.0 if is_final else 0.0
    return max(0.0, min(1.0, value))


def _get_seq(raw_message: Mapping[str, Any], default_seq: int) -> int:
    raw_seq = raw_message.get("seq")
    if isinstance(raw_seq, int) and raw_seq >= 0:
        return raw_seq
    return default_seq


def _is_final(raw_message: Mapping[str, Any]) -> bool:
    if raw_message.get("is_final") is True:
        return True
    event_type = str(raw_message.get("type", "")).lower()
    result_type = str(raw_message.get("result_type", "")).lower()
    return event_type in {"final", ASR_FINAL} or result_type == "final"


def normalize_asr_message(
    raw_message: Mapping[str, Any],
    *,
    default_seq: int,
    utterance_id_factory: Callable[[], str] | None = None,
) -> dict[str, Any]:
    """Normalize one upstream ASR message to asr.partial/asr.final."""
    final = _is_final(raw_message)
    seq = _get_seq(raw_message, default_seq)
    text = _get_text(raw_message)
    stability = _get_stability(raw_message, is_final=final)

    payload: dict[str, Any] = {
        "text": text,
        "stability": stability,
        "seq": seq,
    }

    if final:
        utterance_id = raw_message.get("utterance_id")
        if not utterance_id:
            if utterance_id_factory is None:
                utterance_id = str(uuid4())
            else:
                utterance_id = utterance_id_factory()
        payload["utterance_id"] = str(utterance_id)
        return {"type": ASR_FINAL, "payload": payload}

    return {"type": ASR_PARTIAL, "payload": payload}
