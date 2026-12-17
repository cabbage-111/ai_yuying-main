# Trace Context Utilities

Minimal shared helpers to keep `trace_id`, `call_id`, and `session_id` consistent across logs.

## What is included

- `context.py`: context propagation helpers (`set_trace_context`, `bind_trace_context`, `trace_context_scope`).
- `logging.py`: logging filter/formatter that injects trace fields in every log line.

## Example

```python
from libs.common.trace import bind_trace_context, configure_trace_logging

configure_trace_logging()
bind_trace_context({"trace_id": "t1", "call_id": "c1", "session_id": "s1"})
```
