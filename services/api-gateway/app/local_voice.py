import json
import select
from pathlib import Path
import subprocess
import threading

ROOT = Path(__file__).resolve().parents[3]
slot = threading.Lock()


worker = None


def recognize(audio):
    global worker
    if worker is None or worker.poll() is not None:
        worker = subprocess.Popen(
            [ROOT / ".venv/bin/python", ROOT / "services/asr-service/local_base.py", "--worker"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        )
    try:
        worker.stdin.write(f"{len(audio)}\n".encode() + audio)
        worker.stdin.flush()
        if not select.select([worker.stdout], [], [], 120)[0]:
            raise TimeoutError()
        text = json.loads(worker.stdout.readline())
    except (ValueError, OSError):
        worker.kill()
        worker.wait()
        worker = None
        raise
    if not isinstance(text, str):
        raise ValueError("invalid audio")
    return text


def transcribe(handler):
    handler._require_auth()
    trace = handler._require_trace_id()
    size = int(handler.headers.get("Content-Length", "0"))
    if handler.client_address[0] not in ("127.0.0.1", "::1"):
        handler._raise_api_error(403, "local only", trace)
    if not 0 < size <= 8 * 1024 * 1024:
        handler._raise_api_error(413, "invalid recording length", trace)
    if not slot.acquire(False):
        handler._raise_api_error(429, "busy", trace)
    try:
        handler.connection.settimeout(20)
        text = recognize(handler.rfile.read(size))
    except (OSError, ValueError, subprocess.SubprocessError):
        handler._raise_api_error(503, "check local Whisper, Metal and ffmpeg", trace)
    finally:
        slot.release()
    handler._send_json(200, {"text": text})
