# Error Normalization Utilities

Shared error envelope helpers aligned with `libs/contracts/error-codes.md`.

## Guarantees

- Unified envelope: `code`, `message`, `retryable`, `trace_id`.
- REST and WS code sets validated separately.
- Retryability and HTTP status mappings follow contracts.

## Example

```python
from libs.common.errors import build_rest_error_response

resp = build_rest_error_response("UPSTREAM_TIMEOUT", "tts timeout")
# => {"status_code": 504, "body": {"code": ..., "trace_id": ...}}
```
