"""Read a browser recording from stdin. Emit only the transcript on stdout."""
import json
import os
import sys
import subprocess
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
import numpy as np
import mlx_whisper

model = Path(__file__).resolve().parents[2] / ".models/whisper-base"
if not (model / "weights.npz").is_file():
    raise SystemExit("Missing local Base weights")
def recognize(audio):
    raw = subprocess.run([
        "ffmpeg", "-v", "error", "-protocol_whitelist", "pipe", "-i", "pipe:0",
        "-t", "121", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"
    ], input=audio, stdout=subprocess.PIPE, timeout=15, check=True).stdout
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
    if len(samples) < 3200 or np.abs(samples).max() <= 0.003:
        return ""
    result = mlx_whisper.transcribe(samples, path_or_hf_repo=str(model),
        language="zh", temperature=0.0, verbose=None, initial_prompt="以下是简体中文访谈记录。")
    return result["text"].strip()


if __name__ == "__main__":
    if "--worker" in sys.argv:
        # One length-prefixed recording per request. Keep Metal weights resident.
        while header := sys.stdin.buffer.readline():
            audio = sys.stdin.buffer.read(int(header))
            try:
                text = recognize(audio)
            except (ValueError, subprocess.SubprocessError):
                text = None
            print(json.dumps(text), flush=True)
            del audio, text
    else:
        print(recognize(sys.stdin.buffer.read()))
