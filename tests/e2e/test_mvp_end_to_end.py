from __future__ import annotations

import json
import socket
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from typing import Any, Iterable


REPO_ROOT = Path(__file__).resolve().parents[2]

IMPORT_PATHS = [
    REPO_ROOT,
    REPO_ROOT / "services" / "api-gateway",
    REPO_ROOT / "services" / "rtc-gateway",
    REPO_ROOT / "services" / "asr-service",
    REPO_ROOT / "services" / "dialog-manager",
    REPO_ROOT / "services" / "tts-service",
    REPO_ROOT / "services" / "retrieval-service" / "src",
    REPO_ROOT / "libs" / "common" / "providers" / "embedding" / "src",
]
for path in IMPORT_PATHS:
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)


from app.config import Settings  # noqa: E402
from app.server import create_server  # noqa: E402
from app.store import CallRecord, RelationalStore  # noqa: E402
from asr_service.adapter import AsrAdapterService  # noqa: E402
from dialog_manager import DialogManager  # noqa: E402
from agent_graph.tools import ToolRegistry  # noqa: E402
from libs.common.providers.llm import LLMGenerationCanceled  # noqa: E402
from retrieval_service.milvus_client import MilvusClient, MilvusUnavailableError  # noqa: E402
from retrieval_service.milvus_repository import MilvusRepository  # noqa: E402
from retrieval_service.pipeline import RetrievalPipeline  # noqa: E402
from retrieval_service.types import RetrievalRequest  # noqa: E402
from rtc_gateway.gateway import RtcGateway  # noqa: E402
from tts_adapter import (  # noqa: E402
    CancelTokenRegistry,
    TTSRequest,
    TTSService,
    UpstreamTTSProviderError,
)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _json_request(
    url: str,
    *,
    method: str,
    headers: dict[str, str],
    body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url=url, method=method, headers=headers, data=data)
    with urllib.request.urlopen(req, timeout=3.0) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
        return int(resp.status), payload


class _FakeASRUpstream:
    def __init__(self) -> None:
        self.response_headers = {"X-Tt-Logid": "tt-logid-001"}

    def recognize_stream(self, audio_chunks: Iterable[bytes]) -> Iterable[dict[str, Any]]:
        # Consume chunks to simulate streaming input.
        _ = list(audio_chunks)
        yield {"type": "partial", "text": "我想", "stability": 0.6, "seq": 1}
        yield {"type": "final", "text": "我想查订单", "is_final": True, "seq": 2, "utterance_id": "utt-1"}


class _FakeLLMProvider:
    def stream_chat(self, request, *, cancel_event=None):  # noqa: ANN001
        del request
        chunks = ["好的，", "请提供订单号。"]
        for chunk in chunks:
            if cancel_event is not None and cancel_event.is_set():
                raise LLMGenerationCanceled("ct-canceled")
            yield chunk


class _FailingLLMProvider:
    def stream_chat(self, request, *, cancel_event=None):  # noqa: ANN001
        del request, cancel_event
        raise RuntimeError("llm upstream timeout")


class _ChunkTTSProvider:
    def synthesize_stream(self, *, text: str, voice: str, cancel_check):  # noqa: ANN001
        del text, voice
        if cancel_check():
            return
        yield b"chunk-a"
        if cancel_check():
            return
        yield b"chunk-b"


class _FailingTTSProvider:
    def synthesize_stream(self, *, text: str, voice: str, cancel_check):  # noqa: ANN001
        del text, voice, cancel_check
        raise UpstreamTTSProviderError("tts timeout", provider_request_id="tts-req-001")


class _EmbeddingProviderStub:
    def embed(self, request):  # noqa: ANN001
        del request
        return [[0.2, 0.3, 0.4]]


class _MilvusAdapterOk:
    def connect(self, config):  # noqa: ANN001
        self._cfg = config

    def has_collection(self, collection_name):  # noqa: ANN001
        return True

    def create_collection(self, collection_name, vector_dim):  # noqa: ANN001
        del collection_name, vector_dim

    def upsert(self, collection_name, rows):  # noqa: ANN001
        del collection_name, rows

    def search(self, collection_name, vector, top_k, expr, output_fields):  # noqa: ANN001
        del collection_name, vector, top_k, expr, output_fields
        return [
            {
                "doc_id": "doc-01",
                "chunk_id": "chunk-01",
                "score": 0.93,
                "tenant_id": "tenant-a",
                "permission_tags": '["vip"]',
            },
            {
                "doc_id": "doc-02",
                "chunk_id": "chunk-02",
                "score": 0.88,
                "tenant_id": "tenant-a",
                "permission_tags": '["public"]',
            },
        ]


class _MilvusAdapterDown:
    def connect(self, config):  # noqa: ANN001
        del config

    def has_collection(self, collection_name):  # noqa: ANN001
        del collection_name
        return True

    def create_collection(self, collection_name, vector_dim):  # noqa: ANN001
        del collection_name, vector_dim

    def upsert(self, collection_name, rows):  # noqa: ANN001
        del collection_name, rows

    def search(self, collection_name, vector, top_k, expr, output_fields):  # noqa: ANN001
        del collection_name, vector, top_k, expr, output_fields
        raise MilvusUnavailableError("connection refused")


class E2EAiCustomerServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self._store = RelationalStore(
            driver="sqlite",
            mysql_dsn="",
            sqlite_path=str(Path(self._tmp_dir.name) / "aics.sqlite3"),
        )
        self._store.connect()

        port = _find_free_port()
        self._settings = Settings(
            host="127.0.0.1",
            port=port,
            rel_db_driver="sqlite",
            mysql_dsn="",
            sqlite_path=str(Path(self._tmp_dir.name) / "aics.sqlite3"),
            widget_app_id="demo-app",
            widget_locale="zh-CN",
            handoff_enabled=True,
            privacy_notice="test-notice",
            ws_url=f"ws://127.0.0.1:{port}/ws",
            ws_protocol="json.realtime.v1",
        )
        self._server = create_server(self._settings, self._store)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        self._base_url = f"http://127.0.0.1:{self._server.server_address[1]}"

    def tearDown(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2.0)
        self._store.close()
        self._tmp_dir.cleanup()

    def test_voice_round_trip_happy_path(self) -> None:
        headers = {
            "Authorization": "Bearer test-token",
            "X-Trace-Id": "trace-e2e-001",
            "Content-Type": "application/json",
        }

        # 1) Widget config
        status, config = _json_request(
            f"{self._base_url}/v1/widget/config",
            method="GET",
            headers=headers,
        )
        self.assertEqual(status, 200)
        self.assertEqual(config["trace_id"], "trace-e2e-001")

        # 2) Create call
        status, created = _json_request(
            f"{self._base_url}/v1/calls",
            method="POST",
            headers=headers,
            body={
                "app_id": "demo-app",
                "channel": "web",
                "mode": "voice",
                "user": {"device_id": "device-1", "user_id": "u-1", "locale": "zh-CN"},
            },
        )
        self.assertEqual(status, 200)
        call_id = created["call_id"]
        self.assertTrue(call_id)

        # 3) RTC join and signal forwarding
        rtc = RtcGateway()
        join = rtc.handle_client_event(
            {
                "type": "client.join",
                "call_id": call_id,
                "trace_id": "trace-e2e-001",
                "ts_ms": 1730000000000,
                "payload": {"room_id": created["rtc"]["room_id"], "token": created["ws"]["token"]},
            },
            connection_id="conn-1",
        )
        self.assertEqual(join.outgoing_events[0]["type"], "server.joined")
        self.assertEqual(join.upstream_events[0]["type"], "session.join")

        # 4) ASR normalize
        asr_service = AsrAdapterService(_FakeASRUpstream())
        asr_events = list(asr_service.transcribe_stream([b"aaa", b"bbb"], trace_id="trace-e2e-001"))
        self.assertEqual(asr_events[0]["type"], "asr.partial")
        self.assertEqual(asr_events[1]["type"], "asr.final")

        # 5) Dialog generation from ASR final
        dialog = DialogManager(llm_provider=_FakeLLMProvider())
        dialog_events = dialog.handle_event(
            {
                "type": "asr.final",
                "call_id": call_id,
                "trace_id": "trace-e2e-001",
                "event_id": "evt-asr-final-1",
                "ts_ms": 1730000001000,
                "payload": asr_events[1]["payload"],
            }
        )
        self.assertTrue(any(evt["type"] == "agent.text.final" for evt in dialog_events))
        final_evt = [evt for evt in dialog_events if evt["type"] == "agent.text.final"][0]
        self.assertIn("订单", final_evt["payload"]["text"])

        # 6) TTS stream
        tts = TTSService(_ChunkTTSProvider())
        tts_events = list(
            tts.stream_events(
                TTSRequest(
                    call_id=call_id,
                    trace_id="trace-e2e-001",
                    msg_id=final_evt["payload"]["msg_id"],
                    text=final_evt["payload"]["text"],
                    cancel_token="ct-1",
                ),
                cancel_registry=CancelTokenRegistry(),
            )
        )
        self.assertEqual(tts_events[0]["type"], "tts.start")
        self.assertEqual(tts_events[-1]["type"], "tts.end")

        # 7) End call and feedback
        status, ended = _json_request(
            f"{self._base_url}/v1/calls/{call_id}/end",
            method="POST",
            headers=headers,
            body={"reason": "user_hangup"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(ended["ended"])

        # Idempotent end
        status, ended_again = _json_request(
            f"{self._base_url}/v1/calls/{call_id}/end",
            method="POST",
            headers=headers,
            body={"reason": "user_hangup"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(ended_again["ended"])

        status, feedback = _json_request(
            f"{self._base_url}/v1/calls/{call_id}/feedback",
            method="POST",
            headers=headers,
            body={"score": 5, "solved": True, "tags": ["fast"], "comment": "ok"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(feedback["accepted"])

    def test_barge_in_cancels_dialog_generation(self) -> None:
        dialog = DialogManager(llm_provider=_FakeLLMProvider())
        call_id = "call-barge-in-1"
        trace_id = "trace-barge-in-1"

        # Pre-cancel the same token as the next turn uses.
        dialog.handle_event(
            {
                "type": "client.barge_in",
                "call_id": call_id,
                "trace_id": trace_id,
                "event_id": "evt-barge-1",
                "ts_ms": 1730000002000,
                "payload": {"cancel_token": "ct-cancel-me"},
            }
        )

        events = dialog.handle_event(
            {
                "type": "asr.final",
                "call_id": call_id,
                "trace_id": trace_id,
                "event_id": "evt-asr-final-2",
                "ts_ms": 1730000003000,
                "payload": {
                    "text": "你好",
                    "seq": 1,
                    "utterance_id": "utt-cancel",
                    "cancel_token": "ct-cancel-me",
                },
            }
        )
        self.assertTrue(any(evt["type"] == "error" for evt in events))
        err = [evt for evt in events if evt["type"] == "error"][0]
        self.assertEqual(err["payload"]["code"], "BARGE_IN_CANCELED")

    def test_dialog_graph_ui_action_and_client_action_roundtrip(self) -> None:
        dialog = DialogManager(llm_provider=_FakeLLMProvider())
        call_id = "call-ui-action-1"
        trace_id = "trace-ui-action-1"

        first_turn_events = dialog.handle_event(
            {
                "type": "asr.final",
                "call_id": call_id,
                "trace_id": trace_id,
                "event_id": "evt-asr-handoff-1",
                "ts_ms": 1730000003500,
                "payload": {
                    "text": "我要转人工",
                    "seq": 1,
                    "utterance_id": "utt-handoff-1",
                },
            }
        )
        self.assertTrue(any(evt["type"] == "handoff.request" for evt in first_turn_events))
        ui_events = [evt for evt in first_turn_events if evt["type"] == "ui.action"]
        self.assertTrue(ui_events)
        first_action = ui_events[0]["payload"]["actions"][0]

        second_turn_events = dialog.handle_event(
            {
                "type": "client.action",
                "call_id": call_id,
                "trace_id": trace_id,
                "event_id": "evt-client-action-1",
                "ts_ms": 1730000003600,
                "payload": {
                    "action_id": first_action["action_id"],
                    "label": first_action["label"],
                    "value": first_action["value"],
                },
            }
        )
        self.assertTrue(any(evt["type"] == "agent.text.final" for evt in second_turn_events))

    def test_dialog_graph_tool_timeout_degrades_to_fallback(self) -> None:
        def _bad_order_query(order_id: str = "", trace_id: str = "") -> dict[str, str]:
            del order_id, trace_id
            raise RuntimeError("order tool timeout")

        dialog = DialogManager(
            llm_provider=_FailingLLMProvider(),
            tool_registry=ToolRegistry(order_query=_bad_order_query),
            fallback_short_reply="fallback from tool timeout",
        )
        events = dialog.handle_event(
            {
                "type": "asr.final",
                "call_id": "call-tool-degrade-1",
                "trace_id": "trace-tool-degrade-1",
                "event_id": "evt-tool-degrade-1",
                "ts_ms": 1730000003700,
                "payload": {
                    "text": "帮我查一下order 123",
                    "seq": 1,
                    "utterance_id": "utt-tool-degrade-1",
                },
            }
        )
        finals = [evt for evt in events if evt["type"] == "agent.text.final"]
        self.assertTrue(finals)
        self.assertEqual(finals[-1]["payload"]["text"], "fallback from tool timeout")

    def test_tts_failure_degrades_to_text(self) -> None:
        tts = TTSService(_FailingTTSProvider())
        events = list(
            tts.stream_events(
                TTSRequest(
                    call_id="call-tts-fail-1",
                    trace_id="trace-tts-fail-1",
                    msg_id="msg-1",
                    text="fallback text",
                    cancel_token="ct-tts-fail",
                )
            )
        )
        event_types = [evt["type"] for evt in events]
        self.assertEqual(event_types[0], "tts.start")
        self.assertIn("error", event_types)
        self.assertIn("agent.text.final", event_types)
        self.assertEqual(event_types[-1], "tts.end")

    def test_retrieval_success_and_milvus_degrade(self) -> None:
        ok_client = MilvusClient(
            config=type("Cfg", (), {"collection_name": "rag", "vector_dim": 3})(),
            adapter=_MilvusAdapterOk(),
        )
        ok_pipeline = RetrievalPipeline(
            embedding_provider=_EmbeddingProviderStub(),
            milvus_repository=MilvusRepository(ok_client),
        )
        ok_response = ok_pipeline.retrieve(
            RetrievalRequest(
                query_text="refund policy",
                tenant_id="tenant-a",
                permission_tags=["vip"],
                top_k=5,
                trace_id="trace-retrieval-ok",
            )
        )
        self.assertFalse(ok_response.degraded)
        self.assertEqual(len(ok_response.results), 1)
        self.assertEqual(ok_response.results[0].doc_id, "doc-01")
        self.assertEqual(ok_response.results[0].chunk_id, "chunk-01")

        down_client = MilvusClient(
            config=type("Cfg", (), {"collection_name": "rag", "vector_dim": 3})(),
            adapter=_MilvusAdapterDown(),
        )
        down_pipeline = RetrievalPipeline(
            embedding_provider=_EmbeddingProviderStub(),
            milvus_repository=MilvusRepository(down_client),
        )
        down_response = down_pipeline.retrieve(
            RetrievalRequest(
                query_text="where is order",
                tenant_id="tenant-a",
                permission_tags=["vip"],
                top_k=3,
                trace_id="trace-retrieval-down",
            )
        )
        self.assertTrue(down_response.degraded)
        self.assertIsNotNone(down_response.error)
        assert down_response.error is not None
        self.assertEqual(down_response.error["code"], "RETRIEVAL_ERROR")


if __name__ == "__main__":
    unittest.main()
