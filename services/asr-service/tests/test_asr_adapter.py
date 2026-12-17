from __future__ import annotations

import logging
import sys
import unittest
from pathlib import Path
from typing import Any, Iterable, Mapping

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from asr_service.adapter import AsrAdapterService
from asr_service.errors import ASR_UPSTREAM_ERROR, map_upstream_exception
from asr_service.events import ASR_FINAL, ASR_PARTIAL, normalize_asr_message
from asr_service.logging_context import build_log_context, extract_upstream_request_id


class FakeUpstreamClient:
    def __init__(self, messages: list[Mapping[str, Any]], headers: Mapping[str, str] | None = None) -> None:
        self._messages = messages
        self._headers = headers or {}

    @property
    def response_headers(self) -> Mapping[str, str]:
        return self._headers

    def recognize_stream(self, audio_chunks: Iterable[bytes]) -> Iterable[Mapping[str, Any]]:
        _ = list(audio_chunks)
        for message in self._messages:
            yield message


class FailingUpstreamClient:
    def __init__(self, exc: Exception, headers: Mapping[str, str] | None = None) -> None:
        self._exc = exc
        self._headers = headers or {}

    @property
    def response_headers(self) -> Mapping[str, str]:
        return self._headers

    def recognize_stream(self, audio_chunks: Iterable[bytes]) -> Iterable[Mapping[str, Any]]:
        _ = list(audio_chunks)
        raise self._exc
        yield {}


class CaptureHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


class AsrAdapterTests(unittest.TestCase):
    def test_partial_and_final_event_shape(self) -> None:
        partial = normalize_asr_message({"text": "ni hao", "stability": 0.35}, default_seq=7)
        self.assertEqual(partial["type"], ASR_PARTIAL)
        self.assertEqual(partial["payload"]["text"], "ni hao")
        self.assertEqual(partial["payload"]["stability"], 0.35)
        self.assertEqual(partial["payload"]["seq"], 7)

        final = normalize_asr_message(
            {"type": "final", "text": "你好", "stability": 0.98, "seq": 8, "utterance_id": "utt-1"},
            default_seq=0,
        )
        self.assertEqual(final["type"], ASR_FINAL)
        self.assertEqual(final["payload"]["text"], "你好")
        self.assertEqual(final["payload"]["stability"], 0.98)
        self.assertEqual(final["payload"]["seq"], 8)
        self.assertEqual(final["payload"]["utterance_id"], "utt-1")

    def test_final_event_auto_generates_utterance_id(self) -> None:
        final = normalize_asr_message({"is_final": True, "text": "done"}, default_seq=3)
        self.assertEqual(final["type"], ASR_FINAL)
        self.assertEqual(final["payload"]["seq"], 3)
        self.assertIn("utterance_id", final["payload"])
        self.assertTrue(final["payload"]["utterance_id"])

    def test_extract_upstream_request_id(self) -> None:
        request_id = extract_upstream_request_id({"X-Tt-Logid": "logid-123"})
        self.assertEqual(request_id, "logid-123")

        context = build_log_context(trace_id="trace-1", headers={"x-tt-logid": "logid-2"})
        self.assertEqual(context["trace_id"], "trace-1")
        self.assertEqual(context["upstream_request_id"], "logid-2")

    def test_timeout_and_exception_map_to_same_code(self) -> None:
        timeout_error = map_upstream_exception(TimeoutError("upstream timeout"))
        generic_error = map_upstream_exception(RuntimeError("provider blew up"))

        self.assertEqual(timeout_error.code, ASR_UPSTREAM_ERROR)
        self.assertEqual(generic_error.code, ASR_UPSTREAM_ERROR)

    def test_service_logs_upstream_request_id_and_maps_error(self) -> None:
        logger = logging.getLogger("asr-test")
        logger.setLevel(logging.DEBUG)
        logger.handlers.clear()
        capture = CaptureHandler()
        logger.addHandler(capture)

        client = FailingUpstreamClient(
            TimeoutError("request timed out"),
            headers={"X-Tt-Logid": "tt-req-001"},
        )
        service = AsrAdapterService(client, logger=logger)

        with self.assertRaises(Exception) as raised:
            list(service.transcribe_stream([b"pcm"], trace_id="trace-xyz"))
        mapped = raised.exception
        self.assertEqual(getattr(mapped, "code"), ASR_UPSTREAM_ERROR)
        self.assertEqual(getattr(mapped, "upstream_request_id"), "tt-req-001")

        error_records = [record for record in capture.records if record.levelname == "ERROR"]
        self.assertEqual(len(error_records), 1)
        context = getattr(error_records[0], "asr_context")
        self.assertEqual(context["trace_id"], "trace-xyz")
        self.assertEqual(context["upstream_request_id"], "tt-req-001")


if __name__ == "__main__":
    unittest.main()
