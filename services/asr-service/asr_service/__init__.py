"""ASR adapter primitives for MVP scaffolding."""

from .adapter import AsrAdapterService, UpstreamASRClient
from .errors import ASR_UPSTREAM_ERROR, AsrServiceError, map_upstream_exception
from .events import ASR_FINAL, ASR_PARTIAL, normalize_asr_message
from .logging_context import build_log_context, extract_upstream_request_id

__all__ = [
    "ASR_FINAL",
    "ASR_PARTIAL",
    "ASR_UPSTREAM_ERROR",
    "AsrAdapterService",
    "AsrServiceError",
    "UpstreamASRClient",
    "build_log_context",
    "extract_upstream_request_id",
    "map_upstream_exception",
    "normalize_asr_message",
]
