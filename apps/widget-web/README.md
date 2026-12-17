# widget-web (MVP controller core)

This package contains a minimal Call Widget controller implementation for MVP.

## State machine

`Idle -> Connecting -> Listening -> Thinking -> Speaking -> Ended`

## Implemented event handling

- `asr.partial`
- `asr.final`
- `agent.delta` and `agent.text.delta`
- `agent.final`, `agent.text.final`, and `final`
- `tts.start`
- `tts.end`
- `error`

## Barge-in

`bargeIn()` always does:

1. `player.stop()`
2. sends `client.barge_in` with `cancel_token`

`asr.partial` received in `Speaking` also auto-triggers barge-in.

## text_fallback

- `startSession({ mode: "text_fallback" })` starts fallback mode directly.
- `enableTextFallback(reason)` allows runtime fallback switch.
- Voice stack errors (e.g. `TTS_UNAVAILABLE`) auto-switch to `text_fallback`.

## Quick test

```bash
cd apps/widget-web
npm test
```
