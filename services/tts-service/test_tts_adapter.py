import unittest

from tts_adapter import (
    CancelTokenRegistry,
    TTSRequest,
    TTSService,
    UpstreamTTSProviderError,
)


class FakeProvider:
    def __init__(self, chunks=None, error=None, on_step=None):
        self._chunks = list(chunks or [])
        self._error = error
        self._on_step = on_step
        self.calls = 0
        self.steps = 0

    def synthesize_stream(self, *, text, voice, cancel_check):
        self.calls += 1
        if self._error is not None:
            raise self._error
        for chunk in self._chunks:
            self.steps += 1
            if self._on_step is not None:
                self._on_step(self.steps)
            if cancel_check():
                return
            yield chunk


class TTSServiceTest(unittest.TestCase):
    def _request(self, cancel_token=None):
        return TTSRequest(
            call_id="call-1",
            trace_id="trace-1",
            msg_id="msg-1",
            text="fallback text",
            voice="alloy",
            cancel_token=cancel_token,
        )

    def test_stream_success_emits_tts_start_and_end(self):
        service = TTSService(FakeProvider(chunks=[b"a", b"b"]))

        events = list(service.stream_events(self._request(), CancelTokenRegistry()))

        self.assertEqual([evt["type"] for evt in events], ["tts.start", "tts.end"])

    def test_cancel_token_interrupts_stream_without_error(self):
        registry = CancelTokenRegistry()
        cancel_token = "cancel-1"

        def on_step(step):
            if step == 1:
                registry.cancel(cancel_token)

        provider = FakeProvider(chunks=[b"a", b"b", b"c"], on_step=on_step)
        service = TTSService(provider)

        events = list(service.stream_events(self._request(cancel_token=cancel_token), registry))

        self.assertEqual([evt["type"] for evt in events], ["tts.start", "tts.end"])
        self.assertEqual(provider.calls, 1)
        self.assertEqual(provider.steps, 1)

    def test_upstream_error_is_mapped_and_degraded_to_text(self):
        provider = FakeProvider(error=RuntimeError("provider timeout"))
        service = TTSService(provider)

        events = list(service.stream_events(self._request(), CancelTokenRegistry()))

        self.assertEqual(
            [evt["type"] for evt in events],
            ["tts.start", "error", "agent.text.final", "tts.end"],
        )
        self.assertEqual(events[1]["payload"]["code"], "TTS_UPSTREAM_ERROR")
        self.assertTrue(events[1]["payload"]["retryable"])
        self.assertEqual(events[2]["payload"]["text"], "fallback text")

    def test_provider_request_id_kept_in_error_detail(self):
        provider = FakeProvider(
            error=UpstreamTTSProviderError(
                "provider broke",
                provider_request_id="req-123",
            )
        )
        service = TTSService(provider)

        events = list(service.stream_events(self._request(), CancelTokenRegistry()))

        self.assertEqual(events[1]["payload"]["code"], "TTS_UPSTREAM_ERROR")
        self.assertEqual(
            events[1]["payload"]["detail"].get("provider_request_id"),
            "req-123",
        )


if __name__ == "__main__":
    unittest.main()
