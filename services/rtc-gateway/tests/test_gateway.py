import unittest

from rtc_gateway import RtcGateway


class _FakeClock:
    def __init__(self, start_ms: int = 1_730_000_000_000):
        self.now_ms = start_ms

    def __call__(self) -> int:
        return self.now_ms

    def tick(self, delta_ms: int) -> None:
        self.now_ms += delta_ms


def _event(
    event_type: str,
    *,
    call_id: str = "c_1",
    trace_id: str = "t_1",
    ts_ms: int = 1_730_000_000_111,
    payload: dict | None = None,
) -> dict:
    return {
        "type": event_type,
        "call_id": call_id,
        "trace_id": trace_id,
        "ts_ms": ts_ms,
        "payload": payload or {},
    }


class RtcGatewayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = _FakeClock()
        self.gateway = RtcGateway(clock_ms=self.clock, session_id_factory=lambda: "s_fixed")

    def _join(self, *, connection_id: str = "ws_1") -> None:
        result = self.gateway.handle_client_event(
            _event("client.join", payload={"room_id": "r_1", "token": "tok_1"}),
            connection_id=connection_id,
        )
        self.assertEqual("server.joined", result.outgoing_events[0]["type"])

    def test_client_join_emits_server_joined_envelope(self) -> None:
        result = self.gateway.handle_client_event(
            _event("client.join", payload={"room_id": "r_1", "token": "tok_1"}),
            connection_id="ws_1",
        )

        self.assertEqual(1, len(result.outgoing_events))
        joined = result.outgoing_events[0]
        self.assertEqual("server.joined", joined["type"])
        self.assertEqual("c_1", joined["call_id"])
        self.assertEqual("t_1", joined["trace_id"])
        self.assertTrue(joined["event_id"].startswith("e_"))
        self.assertEqual(self.clock.now_ms, joined["ts_ms"])
        self.assertEqual(self.clock.now_ms, joined["payload"]["server_ts_ms"])
        self.assertEqual("s_fixed", joined["payload"]["session"]["session_id"])
        self.assertFalse(joined["payload"]["session"]["reconnected"])

    def test_webrtc_offer_and_ice_are_forwarded(self) -> None:
        self._join()

        offer = self.gateway.handle_client_event(
            _event("webrtc.offer", payload={"sdp": "v=0..."}),
            connection_id="ws_1",
        )
        self.assertEqual([], offer.outgoing_events)
        self.assertEqual("webrtc.offer", offer.upstream_events[0]["type"])
        self.assertEqual("v=0...", offer.upstream_events[0]["payload"]["sdp"])

        ice = self.gateway.handle_client_event(
            _event("webrtc.ice", payload={"candidate": "cand-1", "sdpMLineIndex": 0}),
            connection_id="ws_1",
        )
        self.assertEqual([], ice.outgoing_events)
        self.assertEqual("webrtc.ice", ice.upstream_events[0]["type"])
        self.assertEqual("cand-1", ice.upstream_events[0]["payload"]["candidate"])

    def test_client_barge_in_passthrough_cancel_token(self) -> None:
        self._join()
        result = self.gateway.handle_client_event(
            _event("client.barge_in", payload={"cancel_token": "cancel-123"}),
            connection_id="ws_1",
        )
        self.assertEqual([], result.outgoing_events)
        self.assertEqual("client.barge_in", result.upstream_events[0]["type"])
        self.assertEqual("cancel-123", result.upstream_events[0]["payload"]["cancel_token"])
        self.assertEqual({"cancel_token": "cancel-123"}, result.upstream_events[0]["payload"])

    def test_client_text_is_forwarded(self) -> None:
        self._join()
        result = self.gateway.handle_client_event(
            _event("client.text", payload={"text": "hello"}),
            connection_id="ws_1",
        )
        self.assertEqual([], result.outgoing_events)
        self.assertEqual("client.text", result.upstream_events[0]["type"])
        self.assertEqual("hello", result.upstream_events[0]["payload"]["text"])

    def test_client_end_closes_session(self) -> None:
        self._join()
        end_result = self.gateway.handle_client_event(
            _event("client.end", payload={"reason": "user_hangup"}),
            connection_id="ws_1",
        )
        self.assertEqual([], end_result.outgoing_events)
        self.assertEqual("client.end", end_result.upstream_events[0]["type"])

        after_end = self.gateway.handle_client_event(
            _event("client.text", payload={"text": "still there?"}),
            connection_id="ws_1",
        )
        self.assertEqual("error", after_end.outgoing_events[0]["type"])
        self.assertEqual(
            "WS_SESSION_CLOSED",
            after_end.outgoing_events[0]["payload"]["code"],
        )

    def test_disconnect_and_reconnect_within_grace_window(self) -> None:
        self._join(connection_id="ws_1")
        self.gateway.handle_disconnect("c_1", connection_id="ws_1")
        self.clock.tick(5_000)

        reconnect = self.gateway.handle_client_event(
            _event("client.join", payload={"room_id": "r_1", "token": "tok_1"}),
            connection_id="ws_2",
        )
        self.assertEqual("server.joined", reconnect.outgoing_events[0]["type"])
        self.assertTrue(reconnect.outgoing_events[0]["payload"]["session"]["reconnected"])

    def test_disconnect_timeout_closes_session(self) -> None:
        self._join(connection_id="ws_1")
        self.gateway.handle_disconnect("c_1", connection_id="ws_1")
        self.clock.tick(10_001)

        reconnect = self.gateway.handle_client_event(
            _event("client.join", payload={"room_id": "r_1", "token": "tok_1"}),
            connection_id="ws_2",
        )
        self.assertEqual("error", reconnect.outgoing_events[0]["type"])
        self.assertEqual(
            "WS_SESSION_CLOSED",
            reconnect.outgoing_events[0]["payload"]["code"],
        )

    def test_invalid_payload_returns_protocol_error(self) -> None:
        result = self.gateway.handle_client_event(
            _event("client.join", payload={"room_id": "r_1"}),
            connection_id="ws_1",
        )
        self.assertEqual("error", result.outgoing_events[0]["type"])
        self.assertEqual(
            "WS_PROTOCOL_ERROR",
            result.outgoing_events[0]["payload"]["code"],
        )


if __name__ == "__main__":
    unittest.main()
