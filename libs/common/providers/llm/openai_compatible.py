from __future__ import annotations

import ipaddress
import json
import os
from dataclasses import dataclass
from threading import Event
from typing import Iterator, Mapping, Optional, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen


class LLMError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool,
        detail: Optional[Mapping[str, object]] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable
        self.detail = dict(detail or {})


class LLMUpstreamError(LLMError):
    def __init__(
        self,
        message: str,
        *,
        retryable: bool = True,
        detail: Optional[Mapping[str, object]] = None,
    ) -> None:
        super().__init__(
            "LLM_UPSTREAM_ERROR",
            message,
            retryable=retryable,
            detail=detail,
        )


class LLMGenerationCanceled(LLMError):
    def __init__(self, cancel_token: str) -> None:
        super().__init__(
            "BARGE_IN_CANCELED",
            "generation canceled by barge-in",
            retryable=False,
            detail={"cancel_token": cancel_token},
        )


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


@dataclass(frozen=True)
class LLMStreamRequest:
    messages: Sequence[ChatMessage]
    cancel_token: str
    trace_id: str
    temperature: float = 0.2
    max_tokens: Optional[int] = None


def _is_local_or_loopback_host(hostname: str) -> bool:
    normalized = (hostname or "").strip().lower().strip("[]")
    if normalized in {"", "localhost", "0.0.0.0", "::", "::1"}:
        return True
    try:
        ip = ipaddress.ip_address(normalized)
        return ip.is_loopback or ip.is_unspecified
    except ValueError:
        return False


def _assert_online_api_url(base_url: str) -> None:
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("LLM_API_BASE_URL must start with http:// or https://")
    if _is_local_or_loopback_host(parsed.hostname or ""):
        raise ValueError(
            "LLM API must use an online upstream endpoint; local loopback is forbidden"
        )


class OpenAICompatibleLLMProvider:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout_ms: int = 12000,
    ) -> None:
        _assert_online_api_url(base_url)
        self.base_url = base_url.rstrip("/") + "/"
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.timeout_ms = timeout_ms
        if not self.api_key:
            raise ValueError("LLM_API_KEY is required")
        if not self.model:
            raise ValueError("LLM_MODEL is required")

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> "OpenAICompatibleLLMProvider":
        environ = dict(os.environ if env is None else env)
        return cls(
            base_url=environ.get("LLM_API_BASE_URL", "").strip(),
            api_key=environ.get("LLM_API_KEY", "").strip(),
            model=environ.get("LLM_MODEL", "").strip(),
            timeout_ms=int(environ.get("LLM_TIMEOUT_MS", "12000")),
        )

    def stream_chat(
        self,
        request: LLMStreamRequest,
        *,
        cancel_event: Optional[Event] = None,
    ) -> Iterator[str]:
        if cancel_event is not None and cancel_event.is_set():
            raise LLMGenerationCanceled(request.cancel_token)

        payload = {
            "model": self.model,
            "stream": True,
            "temperature": request.temperature,
            "messages": [
                {"role": item.role, "content": item.content} for item in request.messages
            ],
        }
        if request.max_tokens is not None:
            payload["max_tokens"] = request.max_tokens

        url = urljoin(self.base_url, "chat/completions")
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
            "X-Trace-Id": request.trace_id,
        }

        req = Request(url=url, method="POST", data=body, headers=headers)
        try:
            with urlopen(req, timeout=self.timeout_ms / 1000.0) as resp:
                for raw_line in resp:
                    if cancel_event is not None and cancel_event.is_set():
                        raise LLMGenerationCanceled(request.cancel_token)

                    line = raw_line.decode("utf-8", errors="ignore").strip()
                    if not line or line.startswith(":"):
                        continue

                    if line.startswith("data:"):
                        line = line[5:].strip()

                    if line == "[DONE]":
                        return

                    maybe_delta = _extract_delta(line)
                    if maybe_delta is not None:
                        yield maybe_delta
                        continue

                    maybe_final = _extract_final_text(line)
                    if maybe_final is not None:
                        yield maybe_final
                        return

                if cancel_event is not None and cancel_event.is_set():
                    raise LLMGenerationCanceled(request.cancel_token)
        except LLMGenerationCanceled:
            raise
        except HTTPError as exc:
            raise LLMUpstreamError(
                _http_error_message(exc),
                detail={"status": exc.code},
            ) from exc
        except URLError as exc:
            raise LLMUpstreamError(
                f"failed to reach LLM upstream: {exc.reason}",
            ) from exc
        except TimeoutError as exc:
            raise LLMUpstreamError("LLM upstream timeout") from exc
        except Exception as exc:  # pragma: no cover - defensive path
            raise LLMUpstreamError(
                f"unexpected LLM upstream error: {exc}",
            ) from exc


def _extract_delta(line: str) -> Optional[str]:
    try:
        payload = json.loads(line)
    except json.JSONDecodeError:
        return None

    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        return None

    choice = choices[0] if isinstance(choices[0], dict) else {}
    delta = choice.get("delta", {})
    if isinstance(delta, dict):
        content = delta.get("content")
        if isinstance(content, str) and content:
            return content
    return None


def _extract_final_text(line: str) -> Optional[str]:
    try:
        payload = json.loads(line)
    except json.JSONDecodeError:
        return None

    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        return None

    choice = choices[0] if isinstance(choices[0], dict) else {}
    message = choice.get("message", {})
    if isinstance(message, dict):
        content = message.get("content")
        if isinstance(content, str) and content:
            return content
    return None


def _http_error_message(exc: HTTPError) -> str:
    body = ""
    try:
        raw = exc.read().decode("utf-8", errors="ignore")
        body = raw.strip()
    except Exception:
        body = ""

    if body:
        try:
            payload = json.loads(body)
            if isinstance(payload, dict):
                err = payload.get("error")
                if isinstance(err, dict) and isinstance(err.get("message"), str):
                    return err["message"]
        except json.JSONDecodeError:
            pass
        return body
    return f"LLM upstream HTTP {exc.code}"
