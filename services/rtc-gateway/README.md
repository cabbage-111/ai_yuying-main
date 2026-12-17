# rtc-gateway (MVP skeleton)

Minimal RTC gateway logic for websocket envelope handling in MVP.

## Covered client events

- `client.join`
- `webrtc.offer`
- `webrtc.ice`
- `client.end`
- `client.barge_in`
- `client.text`

## Outgoing server events

- `server.joined`
- `error`

Both follow the envelope shape required by `libs/contracts/ws/events.schema.json`.

## Behavior implemented

- Validates required envelope fields and minimal payload constraints.
- Maintains in-memory session state with `active / disconnected / closed`.
- Supports basic reconnect window (`reconnect_grace_ms`, default `10000` ms).
- Closes session on `client.end`.
- Forwards supported client events to upstream with original payload preserved.

## Run tests

```bash
cd services/rtc-gateway
PYTHONPATH=. python3 -m unittest discover -s tests -p "test_*.py"
```
