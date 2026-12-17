# MVP Error Codes

This document defines a normalized error code set for REST and WS contracts.

## Error Envelope

All errors should return:

```json
{
  "code": "UPSTREAM_UNAVAILABLE",
  "message": "tts provider timeout",
  "retryable": true,
  "trace_id": "..."
}
```

## HTTP Mapping

| HTTP | Code | Meaning | Retryable | Typical Action |
| --- | --- | --- | --- | --- |
| 400 | INVALID_ARGUMENT | Request payload or params invalid | false | Fix request and retry manually |
| 401 | UNAUTHENTICATED | Missing/expired/invalid token | false | Refresh token or re-login |
| 403 | FORBIDDEN | No permission or risk control blocked | false | Show fallback and human support |
| 404 | NOT_FOUND | Call/session or resource not found | false | End flow and refresh state |
| 409 | CONFLICT | Idempotency or state conflict | true | Retry with backoff if safe |
| 429 | RATE_LIMITED | Quota/concurrency exceeded | true | Backoff and degrade to text |
| 500 | INTERNAL_ERROR | Server internal error | true | Retry + alert |
| 502 | BAD_GATEWAY | Upstream gateway/proxy error | true | Retry with jitter |
| 503 | UPSTREAM_UNAVAILABLE | ASR/TTS/LLM/provider unavailable | true | Trigger degrade path |
| 504 | UPSTREAM_TIMEOUT | Upstream timeout | true | Retry (idempotent only) |

## WS Event Error `payload.code`

| Code | Source | Meaning | Retryable |
| --- | --- | --- | --- |
| WS_PROTOCOL_ERROR | rtc-gateway | Unsupported message type or invalid payload | false |
| WS_UNAUTHORIZED | gateway | WS token invalid/expired | false |
| WS_SESSION_CLOSED | rtc-gateway | Session already closed | false |
| ASR_UPSTREAM_ERROR | asr-service | ASR provider request failed | true |
| TTS_UPSTREAM_ERROR | tts-service | TTS provider request failed | true |
| LLM_UPSTREAM_ERROR | dialog-manager | LLM provider request failed | true |
| RETRIEVAL_ERROR | retrieval-service | Retrieval query failed | true |
| INTERNAL_ERROR | dialog-manager | LangGraph orchestration execution failed | true |
| BARGE_IN_CANCELED | dialog-manager | Generation canceled by user barge-in | false |

## Notes

1. `retryable=true` does not mean blind retry; respect idempotency rules.
2. All upstream errors should preserve provider request id in logs.
3. API/WS must always include `trace_id` for production debugging.
