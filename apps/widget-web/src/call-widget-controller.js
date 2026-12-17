import { normalizeInboundEvent } from "./event-normalizer.js";

export const CallState = Object.freeze({
  Idle: "Idle",
  Connecting: "Connecting",
  Listening: "Listening",
  Thinking: "Thinking",
  Speaking: "Speaking",
  Ended: "Ended"
});

function defaultId() {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

function shouldFallbackOnError(code) {
  if (typeof code !== "string") {
    return false;
  }

  return /(MIC|AUDIO|TTS|RTC|WEBRTC|DEVICE|PERMISSION)/i.test(code);
}

export class CallWidgetController {
  constructor(options = {}) {
    this.sendEvent = typeof options.sendEvent === "function" ? options.sendEvent : () => {};
    this.player = options.player && typeof options.player.stop === "function" ? options.player : { stop: () => {} };
    this.onStateChange = typeof options.onStateChange === "function" ? options.onStateChange : () => {};
    this.onEvent = typeof options.onEvent === "function" ? options.onEvent : () => {};
    this.onError = typeof options.onError === "function" ? options.onError : () => {};
    this.getNow = typeof options.getNow === "function" ? options.getNow : () => Date.now();
    this.createCancelToken = typeof options.createCancelToken === "function" ? options.createCancelToken : defaultId;

    this.reset();
  }

  reset() {
    this.state = CallState.Idle;
    this.mode = "voice";
    this.callId = "";
    this.traceId = "";
    this.currentCancelToken = "";
    this.currentTtsMsgId = "";
    this.lastAsrPartial = "";
    this.asrFinals = [];
    this.agentStreaming = {};
    this.agentFinals = [];
    this.pendingUiActions = [];
    this.fallbackReason = "";
    this.lastError = null;
    this._emitState(CallState.Idle, "reset");
  }

  startSession({ callId, traceId, mode = "voice" } = {}) {
    if (!callId || !traceId) {
      throw new Error("callId and traceId are required");
    }
    if (mode !== "voice" && mode !== "text_fallback") {
      throw new Error(`unsupported mode: ${mode}`);
    }

    this.callId = callId;
    this.traceId = traceId;
    this.mode = mode;
    this.currentCancelToken = this.createCancelToken();
    this._setState(CallState.Connecting, "session_started");

    if (mode === "text_fallback") {
      this._setState(CallState.Listening, "session_started_text_fallback");
    }
  }

  markConnected() {
    if (this.state === CallState.Ended) {
      return;
    }
    this._setState(CallState.Listening, "connected");
  }

  endSession(reason = "user_hangup") {
    if (this.state === CallState.Ended) {
      return;
    }
    if (this.state === CallState.Speaking) {
      this.player.stop();
    }
    this._sendClientEvent("client.end", { reason });
    this._setState(CallState.Ended, `end:${reason}`);
  }

  enableTextFallback(reason = "manual") {
    if (this.mode === "text_fallback") {
      return;
    }

    if (this.state === CallState.Speaking) {
      this.player.stop();
    }

    this.mode = "text_fallback";
    this.fallbackReason = reason;

    if (this.state !== CallState.Ended) {
      this._setState(CallState.Listening, `text_fallback:${reason}`);
    }
  }

  bargeIn(reason = "user_interrupt") {
    if (this.state === CallState.Ended || !this.callId || !this.traceId) {
      return;
    }

    this.player.stop();
    this.currentCancelToken = this.createCancelToken();
    this._sendClientEvent("client.barge_in", {
      cancel_token: this.currentCancelToken,
      reason
    });
    this._setState(CallState.Listening, `barge_in:${reason}`);
  }

  submitAction(action = {}) {
    if (this.state === CallState.Ended || !this.callId || !this.traceId) {
      return false;
    }
    if (!action || typeof action !== "object" || typeof action.actionId !== "string" || !action.actionId) {
      return false;
    }

    this._sendClientEvent("client.action", {
      action_id: action.actionId,
      label: typeof action.label === "string" ? action.label : "",
      value: typeof action.value === "string" ? action.value : "",
      meta: action.meta && typeof action.meta === "object" ? action.meta : {}
    });
    if (this.state !== CallState.Ended) {
      this._setState(CallState.Thinking, `client.action:${action.actionId}`);
    }
    return true;
  }

  handleServerEvent(rawEvent) {
    const event = normalizeInboundEvent(rawEvent);
    if (!event) {
      return;
    }

    this.onEvent(event);

    switch (event.kind) {
      case "asr.partial":
        if (this.state === CallState.Speaking) {
          this.bargeIn("speech_detected");
        }
        this.lastAsrPartial = event.text;
        if (this.state !== CallState.Ended) {
          this._setState(CallState.Listening, "asr.partial");
        }
        return;

      case "asr.final":
        this.asrFinals.push({
          text: event.text,
          seq: event.seq,
          utteranceId: event.utteranceId
        });
        if (this.state !== CallState.Ended) {
          this._setState(CallState.Thinking, "asr.final");
        }
        return;

      case "agent.delta":
        this.agentStreaming[event.msgId] = (this.agentStreaming[event.msgId] || "") + event.delta;
        if (this.state !== CallState.Ended) {
          this._setState(CallState.Thinking, "agent.delta");
        }
        return;

      case "agent.final": {
        const text = event.text || this.agentStreaming[event.msgId] || "";
        this.agentFinals.push({ msgId: event.msgId, text });
        delete this.agentStreaming[event.msgId];
        if (this.mode === "text_fallback" && this.state !== CallState.Ended) {
          this._setState(CallState.Listening, "agent.final_text_fallback");
        }
        return;
      }

      case "tts.start":
        this.currentTtsMsgId = event.msgId;
        if (this.state !== CallState.Ended) {
          this._setState(CallState.Speaking, "tts.start");
        }
        return;

      case "tts.end":
        if (!this.currentTtsMsgId || this.currentTtsMsgId === event.msgId) {
          this.currentTtsMsgId = "";
          if (this.state !== CallState.Ended) {
            this._setState(CallState.Listening, "tts.end");
          }
        }
        return;

      case "error":
        this.lastError = {
          code: event.code,
          message: event.message,
          retryable: event.retryable
        };
        this.onError(this.lastError);
        if (shouldFallbackOnError(event.code) && this.mode === "voice") {
          this.enableTextFallback(`error:${event.code}`);
          return;
        }
        if (!event.retryable) {
          this._setState(CallState.Ended, `error:${event.code}`);
        }
        return;
      case "ui.action":
        this.pendingUiActions = Array.isArray(event.actions) ? [...event.actions] : [];
        return;

      default:
        return;
    }
  }

  getSnapshot() {
    return {
      state: this.state,
      mode: this.mode,
      callId: this.callId,
      traceId: this.traceId,
      currentCancelToken: this.currentCancelToken,
      currentTtsMsgId: this.currentTtsMsgId,
      lastAsrPartial: this.lastAsrPartial,
      asrFinals: [...this.asrFinals],
      agentFinals: [...this.agentFinals],
      pendingUiActions: [...this.pendingUiActions],
      fallbackReason: this.fallbackReason,
      lastError: this.lastError ? { ...this.lastError } : null
    };
  }

  _sendClientEvent(type, payload) {
    this.sendEvent({
      type,
      call_id: this.callId,
      trace_id: this.traceId,
      ts_ms: this.getNow(),
      payload
    });
  }

  _setState(nextState, reason) {
    if (this.state === nextState) {
      return;
    }
    this.state = nextState;
    this._emitState(nextState, reason);
  }

  _emitState(state, reason) {
    this.onStateChange({
      state,
      reason,
      callId: this.callId,
      traceId: this.traceId,
      mode: this.mode
    });
  }
}
