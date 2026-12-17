"""ASR adapter service for normalization, logging and error mapping."""

from __future__ import annotations

import logging
from typing import Any, Iterable, Iterator, Mapping, Protocol

from .errors import AsrServiceError, map_upstream_exception
from .events import normalize_asr_message
from .logging_context import build_log_context, extract_upstream_request_id


class UpstreamASRClient(Protocol):
    """Contract the adapter expects from an upstream ASR client."""

    @property
    def response_headers(self) -> Mapping[str, Any] | None:
        """Most recent upstream response headers."""

    def recognize_stream(self, audio_chunks: Iterable[bytes]) -> Iterable[Mapping[str, Any]]:
        """Yield provider messages during one ASR stream call."""


class AsrAdapterService:
    """Normalize upstream ASR outputs and map provider errors."""

    def __init__(self, upstream_client: UpstreamASRClient, logger: logging.Logger | None = None) -> None:
        self._upstream_client = upstream_client
        self._logger = logger or logging.getLogger(__name__)

    def transcribe_stream(
        self,
        audio_chunks: Iterable[bytes],
        *,
        trace_id: str | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Yield normalized asr.partial/asr.final events for one stream."""
        seq = 0
        try:
            for raw_message in self._upstream_client.recognize_stream(audio_chunks):
                normalized = normalize_asr_message(raw_message, default_seq=seq)
                seq = int(normalized["payload"]["seq"]) + 1
                self._logger.debug(
                    "asr event normalized",
                    extra={"asr_context": self._success_context(trace_id), "event_type": normalized["type"]},
                )
                yield normalized
        except AsrServiceError:
            raise
        except Exception as exc:
            upstream_request_id = extract_upstream_request_id(self._upstream_client.response_headers)
            mapped_error = map_upstream_exception(exc, upstream_request_id=upstream_request_id)
            self._logger.error(
                "asr upstream call failed",
                extra={
                    "error_code": mapped_error.code,
                    "asr_context": self._error_context(trace_id, mapped_error),
                },
            )
            raise mapped_error from exc

    def _success_context(self, trace_id: str | None) -> dict[str, Any]:
        return build_log_context(trace_id=trace_id, headers=self._upstream_client.response_headers)

    def _error_context(self, trace_id: str | None, error: AsrServiceError) -> dict[str, Any]:
        context = self._success_context(trace_id)
        context["retryable"] = error.retryable
        return context
