const EVENT_ALIASES = {
  "agent.text.delta": "agent.delta",
  "agent.text.final": "agent.final"
};

function pickText(payload) {
  if (!payload || typeof payload !== "object") {
    return "";
  }

  if (typeof payload.text === "string") {
    return payload.text;
  }

  if (typeof payload.delta === "string") {
    return payload.delta;
  }

  return "";
}

function pickActions(payload) {
  if (!payload || typeof payload !== "object" || !Array.isArray(payload.actions)) {
    return [];
  }
  return payload.actions
    .filter((item) => item && typeof item === "object")
    .map((item) => ({
      actionId: typeof item.action_id === "string" ? item.action_id : "",
      label: typeof item.label === "string" ? item.label : "",
      kind: typeof item.kind === "string" ? item.kind : "button",
      value: typeof item.value === "string" ? item.value : "",
      meta: item.meta && typeof item.meta === "object" ? item.meta : {}
    }))
    .filter((item) => item.actionId && item.label);
}

export function normalizeInboundEvent(rawEvent) {
  if (!rawEvent || typeof rawEvent !== "object") {
    return null;
  }

  const payload = rawEvent.payload && typeof rawEvent.payload === "object" ? rawEvent.payload : {};
  const sourceType = typeof rawEvent.type === "string" ? rawEvent.type : "";
  const type = EVENT_ALIASES[sourceType] || sourceType;

  switch (type) {
    case "asr.partial":
      return {
        kind: "asr.partial",
        type,
        text: pickText(payload),
        seq: typeof payload.seq === "number" ? payload.seq : null,
        stability: typeof payload.stability === "number" ? payload.stability : null,
        raw: rawEvent
      };
    case "asr.final":
      return {
        kind: "asr.final",
        type,
        text: pickText(payload),
        seq: typeof payload.seq === "number" ? payload.seq : null,
        utteranceId: typeof payload.utterance_id === "string" ? payload.utterance_id : "",
        raw: rawEvent
      };
    case "agent.delta":
      return {
        kind: "agent.delta",
        type,
        msgId: typeof payload.msg_id === "string" ? payload.msg_id : "default",
        delta: pickText(payload),
        raw: rawEvent
      };
    case "agent.final":
    case "final":
      return {
        kind: "agent.final",
        type,
        msgId: typeof payload.msg_id === "string" ? payload.msg_id : "default",
        text: pickText(payload),
        raw: rawEvent
      };
    case "tts.start":
      return {
        kind: "tts.start",
        type,
        msgId: typeof payload.msg_id === "string" ? payload.msg_id : "default",
        raw: rawEvent
      };
    case "tts.end":
      return {
        kind: "tts.end",
        type,
        msgId: typeof payload.msg_id === "string" ? payload.msg_id : "default",
        raw: rawEvent
      };
    case "error":
      return {
        kind: "error",
        type,
        code: typeof payload.code === "string" ? payload.code : "UNKNOWN",
        message: typeof payload.message === "string" ? payload.message : "Unknown error",
        retryable: Boolean(payload.retryable),
        raw: rawEvent
      };
    case "ui.action":
      return {
        kind: "ui.action",
        type,
        message: typeof payload.message === "string" ? payload.message : "",
        actions: pickActions(payload),
        raw: rawEvent
      };
    default:
      return {
        kind: type || "unknown",
        type,
        payload,
        raw: rawEvent
      };
  }
}
