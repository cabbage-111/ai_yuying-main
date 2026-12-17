import test from "node:test";
import assert from "node:assert/strict";

import { CallState, CallWidgetController } from "../src/index.js";

function createController() {
  const outbound = [];
  let stopCount = 0;
  const states = [];

  const controller = new CallWidgetController({
    sendEvent: (evt) => outbound.push(evt),
    player: {
      stop: () => {
        stopCount += 1;
      }
    },
    onStateChange: (evt) => states.push(evt),
    createCancelToken: () => "token-fixed",
    getNow: () => 1700000000000
  });

  return {
    controller,
    outbound,
    getStopCount: () => stopCount,
    states
  };
}

test("state machine transitions among Idle/Connecting/Listening/Thinking/Speaking/Ended", () => {
  const { controller } = createController();

  controller.startSession({ callId: "c1", traceId: "t1", mode: "voice" });
  assert.equal(controller.getSnapshot().state, CallState.Connecting);

  controller.markConnected();
  assert.equal(controller.getSnapshot().state, CallState.Listening);

  controller.handleServerEvent({ type: "asr.final", payload: { text: "hello", utterance_id: "u1", seq: 1 } });
  assert.equal(controller.getSnapshot().state, CallState.Thinking);

  controller.handleServerEvent({ type: "tts.start", payload: { msg_id: "m1" } });
  assert.equal(controller.getSnapshot().state, CallState.Speaking);

  controller.handleServerEvent({ type: "tts.end", payload: { msg_id: "m1" } });
  assert.equal(controller.getSnapshot().state, CallState.Listening);

  controller.endSession("user_hangup");
  assert.equal(controller.getSnapshot().state, CallState.Ended);
});

test("handles asr.partial/asr.final/agent delta/final aliases/final/tts.start/end/error", () => {
  const { controller } = createController();
  controller.startSession({ callId: "c1", traceId: "t1" });
  controller.markConnected();

  controller.handleServerEvent({ type: "asr.partial", payload: { text: "ni", stability: 0.5, seq: 1 } });
  controller.handleServerEvent({ type: "asr.final", payload: { text: "ni hao", utterance_id: "u1", seq: 1 } });
  controller.handleServerEvent({ type: "agent.text.delta", payload: { msg_id: "m1", delta: "hello " } });
  controller.handleServerEvent({ type: "agent.delta", payload: { msg_id: "m1", delta: "world" } });
  controller.handleServerEvent({ type: "final", payload: { msg_id: "m1", text: "hello world" } });
  controller.handleServerEvent({ type: "tts.start", payload: { msg_id: "m1" } });
  controller.handleServerEvent({ type: "tts.end", payload: { msg_id: "m1" } });
  controller.handleServerEvent({ type: "error", payload: { code: "MINOR", message: "x", retryable: true } });

  const snapshot = controller.getSnapshot();
  assert.equal(snapshot.lastAsrPartial, "ni");
  assert.equal(snapshot.asrFinals.length, 1);
  assert.equal(snapshot.agentFinals.length, 1);
  assert.equal(snapshot.agentFinals[0].text, "hello world");
  assert.equal(snapshot.state, CallState.Listening);
});

test("barge-in stops playback and sends client.barge_in", () => {
  const { controller, outbound, getStopCount } = createController();
  controller.startSession({ callId: "c1", traceId: "t1" });
  controller.markConnected();
  controller.handleServerEvent({ type: "tts.start", payload: { msg_id: "m1" } });
  assert.equal(controller.getSnapshot().state, CallState.Speaking);

  controller.bargeIn();

  assert.equal(getStopCount(), 1);
  assert.equal(controller.getSnapshot().state, CallState.Listening);
  assert.equal(outbound.length, 1);
  assert.equal(outbound[0].type, "client.barge_in");
  assert.equal(outbound[0].payload.cancel_token, "token-fixed");
});

test("asr.partial during speaking auto-triggers barge-in", () => {
  const { controller, outbound, getStopCount } = createController();
  controller.startSession({ callId: "c1", traceId: "t1" });
  controller.markConnected();
  controller.handleServerEvent({ type: "tts.start", payload: { msg_id: "m1" } });

  controller.handleServerEvent({ type: "asr.partial", payload: { text: "interrupt", stability: 0.6, seq: 2 } });

  assert.equal(getStopCount(), 1);
  assert.equal(controller.getSnapshot().state, CallState.Listening);
  assert.equal(outbound.length, 1);
  assert.equal(outbound[0].type, "client.barge_in");
});

test("supports text_fallback and switches from voice on voice-stack errors", () => {
  const { controller } = createController();
  controller.startSession({ callId: "c1", traceId: "t1" });
  controller.markConnected();
  assert.equal(controller.getSnapshot().mode, "voice");

  controller.handleServerEvent({
    type: "error",
    payload: { code: "TTS_UNAVAILABLE", message: "down", retryable: true }
  });

  const snapshot = controller.getSnapshot();
  assert.equal(snapshot.mode, "text_fallback");
  assert.equal(snapshot.state, CallState.Listening);
});

test("accepts ui.action and sends client.action back to server", () => {
  const { controller, outbound } = createController();
  controller.startSession({ callId: "c1", traceId: "t1" });
  controller.markConnected();

  controller.handleServerEvent({
    type: "ui.action",
    payload: {
      message: "请选择",
      actions: [
        { action_id: "handoff_confirm", label: "确认转人工", kind: "button", value: "handoff" }
      ]
    }
  });

  const snapshot = controller.getSnapshot();
  assert.equal(snapshot.pendingUiActions.length, 1);
  assert.equal(snapshot.pendingUiActions[0].actionId, "handoff_confirm");

  const accepted = controller.submitAction(snapshot.pendingUiActions[0]);
  assert.equal(accepted, true);
  assert.equal(outbound.length, 1);
  assert.equal(outbound[0].type, "client.action");
  assert.equal(outbound[0].payload.action_id, "handoff_confirm");
  assert.equal(controller.getSnapshot().state, CallState.Thinking);
});
