"""Generate a source-linked interview outline using local Ollama."""
import json
from http.client import HTTPException
from pathlib import Path
from runpy import run_path
from urllib.request import Request, urlopen

PROMPT_FILE = Path(__file__).resolve().parents[3] / "prompt" / "material_analysis.py"
QUESTION = {
    "type": "object",
    "required": ["section", "question", "source"],
    "additionalProperties": False,
    "properties": {
        "section": {"type": "string"},
        "question": {"type": "string"},
        "source": {"type": "integer", "minimum": 1},
    },
}
SCHEMA = {
    "type": "object",
    "required": ["questions"],
    "properties": {"questions": {"type": "array", "minItems": 1, "items": QUESTION}},
}


def generate(quotes):
    # Reload the project's fixed prompt on each request so edits take effect immediately.
    prompt = run_path(str(PROMPT_FILE))["MATERIAL_ANALYSIS_PROMPT"]
    material = "\n".join(f"[{i}] {text}" for i, text in enumerate(quotes, 1))
    payload = {
        "model": "qwen2.5:7b-instruct",
        "format": SCHEMA,
        "stream": False,
        "options": {"num_ctx": 24576, "num_predict": 3000},
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": material},
        ],
    }
    request = Request("http://127.0.0.1:11434/api/chat",
                      data=json.dumps(payload, ensure_ascii=False).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=240) as response:
        result = json.load(response)
    content = result["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        raise ValueError("empty model response")
    return {"message": {"content": content}, "done_reason": result.get("done_reason")}


def handle(handler):
    if handler.headers.get_content_type() != "application/json":
        return handler._raise_api_error(415, "JSON required")
    if not 0 < int(handler.headers.get("Content-Length", 0)) <= 100000:
        return handler._raise_api_error(413, "invalid request size")
    quotes = handler._read_json(True).get("quotes")
    if not isinstance(quotes, list) or not quotes or any(
        not isinstance(q, str) or not q.strip() for q in quotes
    ):
        return handler._raise_api_error(400, "non-empty quotes required")
    if sum(map(len, quotes)) > 12000:
        return handler._raise_api_error(413, "materials too long")
    try:
        result = generate(quotes)
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        return handler._raise_api_error(502, "outline generation failed")
    handler._send_json(200, result)
