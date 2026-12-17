from __future__ import annotations

import json
import socket
import time
from typing import Any
from urllib import error, request

from .base import EmbeddingConfig, EmbeddingError, EmbeddingProvider, EmbeddingRequest, HttpPostFn


class OnlineEmbeddingProvider(EmbeddingProvider):
    def __init__(self, config: EmbeddingConfig, *, http_post: HttpPostFn | None = None):
        self._config = config
        self._http_post = http_post or self._default_http_post

    def embed(self, request_data: EmbeddingRequest) -> list[list[float]]:
        if not request_data.texts:
            return []

        payload = {
            "model": self._config.model,
            "input": list(request_data.texts),
        }
        headers = {
            "Authorization": f"Bearer {self._config.api_key}",
            "Content-Type": "application/json",
        }
        if request_data.trace_id:
            headers["X-Trace-Id"] = request_data.trace_id

        timeout_s = self._config.timeout_ms / 1000
        attempts = self._config.max_retries + 1
        last_error: EmbeddingError | None = None

        for attempt in range(1, attempts + 1):
            try:
                status, response = self._http_post(
                    f"{self._config.api_base_url.rstrip('/')}/embeddings",
                    payload,
                    headers,
                    timeout_s,
                )
            except (TimeoutError, socket.timeout):
                last_error = EmbeddingError(
                    reason="timeout",
                    message="embedding request timed out",
                    retryable=True,
                )
            except (error.HTTPError, error.URLError) as exc:
                retryable = self._is_retryable_http_exception(exc)
                reason = "upstream_unavailable" if retryable else "upstream_rejected"
                last_error = EmbeddingError(
                    reason=reason,
                    message=f"embedding upstream error: {exc}",
                    retryable=retryable,
                )
            except Exception as exc:  # pragma: no cover - unexpected path
                last_error = EmbeddingError(
                    reason="unknown",
                    message=f"embedding provider failed unexpectedly: {exc}",
                    retryable=False,
                )
            else:
                if status >= 500:
                    last_error = EmbeddingError(
                        reason="upstream_unavailable",
                        message=f"embedding upstream returned {status}",
                        retryable=True,
                    )
                elif status >= 400:
                    raise EmbeddingError(
                        reason="upstream_rejected",
                        message=f"embedding upstream rejected request with {status}",
                        retryable=False,
                    )
                else:
                    return self._parse_embeddings(response)

            if attempt < attempts:
                time.sleep(self._config.retry_backoff_ms / 1000)

        assert last_error is not None
        raise last_error

    @staticmethod
    def _is_retryable_http_exception(exc: error.HTTPError | error.URLError) -> bool:
        if isinstance(exc, error.HTTPError):
            return exc.code >= 500
        return True

    @staticmethod
    def _parse_embeddings(response: dict[str, Any]) -> list[list[float]]:
        items = response.get("data")
        if not isinstance(items, list):
            raise EmbeddingError(
                reason="invalid_response",
                message="embedding response missing 'data' list",
                retryable=False,
            )

        vectors: list[list[float]] = []
        for item in items:
            vector = item.get("embedding") if isinstance(item, dict) else None
            if not isinstance(vector, list):
                raise EmbeddingError(
                    reason="invalid_response",
                    message="embedding response item missing vector",
                    retryable=False,
                )
            vectors.append([float(dim) for dim in vector])
        return vectors

    @staticmethod
    def _default_http_post(url: str, payload: dict, headers: dict, timeout_s: float) -> tuple[int, dict]:
        request_payload = json.dumps(payload).encode("utf-8")
        req = request.Request(url=url, data=request_payload, headers=headers, method="POST")
        with request.urlopen(req, timeout=timeout_s) as resp:
            status = resp.getcode()
            body = resp.read().decode("utf-8")
        if not body:
            return status, {}
        return status, json.loads(body)
