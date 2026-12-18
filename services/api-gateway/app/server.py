import json
import re
import secrets
import uuid
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from .config import Settings
from . import interviews, outline
from . import local_voice
from .errors import APIError, BackendUnavailableError, ConflictError, NotFoundError
from .store import CallRecord, FeedbackPayload, RelationalStore


END_REASON_SET = {"user_hangup", "timeout", "handoff", "network_error", "server_error"}


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class APIGatewayServer(ThreadingHTTPServer):
    def __init__(self, server_address: tuple[str, int], settings: Settings, store: RelationalStore):
        super().__init__(server_address, APIGatewayHandler)
        self.settings = settings
        self.store = store


class APIGatewayHandler(BaseHTTPRequestHandler):
    server: APIGatewayServer

    def do_GET(self) -> None:
        self._safe_execute(self._do_get)

    def do_POST(self) -> None:
        self._safe_execute(self._do_post)

    def _do_get(self) -> None:
        parsed = urlparse(self.path)
        match = re.fullmatch(r"/v1/interviews/([a-z-]+)", parsed.path)
        if match:
            return interviews.handle(self, match.group(1))
        if parsed.path != "/v1/widget/config":
            self._raise_api_error(HTTPStatus.NOT_FOUND, "route not found")
            return
        self._require_auth()
        trace_id = self._require_trace_id()

        payload = {
            "trace_id": trace_id,
            "app_id": self.server.settings.widget_app_id,
            "locale": self.server.settings.widget_locale,
            "handoff_enabled": self.server.settings.handoff_enabled,
            "privacy_notice": self.server.settings.privacy_notice,
            "rtc": {
                "ice_servers": [
                    {
                        "urls": ["stun:stun.l.google.com:19302"],
                    }
                ]
            },
        }
        self._send_json(HTTPStatus.OK, payload)

    def _do_post(self) -> None:
        if self.path == "/v1/outline":
            return outline.handle(self)
        if self.path == "/v1/asr":
            return local_voice.transcribe(self)
        parsed = urlparse(self.path)
        match = re.fullmatch(r"/v1/interviews/([a-z-]+)", parsed.path)
        if match:
            return interviews.handle(self, match.group(1))
        if parsed.path == "/v1/calls":
            self._handle_create_call()
            return

        matched = re.match(r"^/v1/calls/(?P<call_id>[^/]+)/(?P<action>end|feedback)$", parsed.path)
        if not matched:
            self._raise_api_error(HTTPStatus.NOT_FOUND, "route not found")
            return

        call_id = matched.group("call_id")
        action = matched.group("action")
        if action == "end":
            self._handle_end_call(call_id)
            return
        self._handle_feedback(call_id)

    def _handle_create_call(self) -> None:
        self._require_auth()
        trace_id = self._require_trace_id()
        data = self._read_json(required=True)

        app_id = self._require_string(data, "app_id", trace_id)
        channel = self._require_string(data, "channel", trace_id)
        mode = self._require_string(data, "mode", trace_id)
        user = data.get("user")

        if channel != "web":
            self._raise_api_error(HTTPStatus.BAD_REQUEST, "channel must be web", trace_id)
            return
        if mode not in {"voice", "text_fallback"}:
            self._raise_api_error(
                HTTPStatus.BAD_REQUEST, "mode must be voice or text_fallback", trace_id
            )
            return
        if not isinstance(user, dict):
            self._raise_api_error(HTTPStatus.BAD_REQUEST, "user is required", trace_id)
            return

        device_id = self._require_string(user, "device_id", trace_id)
        user_id = user.get("user_id")
        locale = user.get("locale") or self.server.settings.widget_locale

        call_id = uuid.uuid4().hex
        created_at = utc_now_iso()
        record = CallRecord(
            call_id=call_id,
            trace_id=trace_id,
            app_id=app_id,
            channel=channel,
            mode=mode,
            user_id=user_id,
            device_id=device_id,
            locale=locale,
            created_at=created_at,
        )

        try:
            self.server.store.create_call(record)
        except ConflictError as exc:
            self._raise_api_error(HTTPStatus.CONFLICT, str(exc), trace_id)
            return
        except BackendUnavailableError:
            self._raise_api_error(HTTPStatus.SERVICE_UNAVAILABLE, "database unavailable", trace_id)
            return

        payload = {
            "call_id": call_id,
            "trace_id": trace_id,
            "ws": {
                "url": self.server.settings.ws_url,
                "protocol": self.server.settings.ws_protocol,
                "token": secrets.token_urlsafe(24),
            },
            "rtc": {
                "room_id": f"room-{call_id}",
                "ice_servers": [
                    {
                        "urls": ["stun:stun.l.google.com:19302"],
                    }
                ],
                "sdp_semantics": "unified-plan",
            },
            "ui": {
                "privacy_notice_required": bool(self.server.settings.privacy_notice),
                "handoff_enabled": self.server.settings.handoff_enabled,
            },
        }
        self._send_json(HTTPStatus.OK, payload)

    def _handle_end_call(self, call_id: str) -> None:
        self._require_auth()
        trace_id = self._require_trace_id()
        data = self._read_json(required=False)

        reason = data.get("reason") if isinstance(data, dict) else None
        if reason is not None and reason not in END_REASON_SET:
            self._raise_api_error(HTTPStatus.BAD_REQUEST, "invalid end reason", trace_id)
            return

        ended_at = utc_now_iso()
        try:
            call = self.server.store.end_call(call_id, reason, ended_at)
        except NotFoundError:
            self._raise_api_error(HTTPStatus.NOT_FOUND, "call not found", trace_id)
            return
        except BackendUnavailableError:
            self._raise_api_error(HTTPStatus.SERVICE_UNAVAILABLE, "database unavailable", trace_id)
            return

        payload = {
            "call_id": call_id,
            "ended": True,
            "ended_at": call.get("ended_at") or ended_at,
        }
        self._send_json(HTTPStatus.OK, payload)

    def _handle_feedback(self, call_id: str) -> None:
        self._require_auth()
        trace_id = self._require_trace_id()
        data = self._read_json(required=True)

        score = data.get("score")
        if not isinstance(score, int) or score < 1 or score > 5:
            self._raise_api_error(HTTPStatus.BAD_REQUEST, "score must be integer 1..5", trace_id)
            return

        comment = data.get("comment")
        if comment is not None:
            if not isinstance(comment, str):
                self._raise_api_error(HTTPStatus.BAD_REQUEST, "comment must be string", trace_id)
                return
            if len(comment) > 500:
                self._raise_api_error(HTTPStatus.BAD_REQUEST, "comment too long", trace_id)
                return

        solved = data.get("solved")
        if solved is not None and not isinstance(solved, bool):
            self._raise_api_error(HTTPStatus.BAD_REQUEST, "solved must be boolean", trace_id)
            return

        tags = data.get("tags")
        if tags is not None:
            if not isinstance(tags, list) or not all(isinstance(item, str) for item in tags):
                self._raise_api_error(HTTPStatus.BAD_REQUEST, "tags must be string array", trace_id)
                return

        try:
            self.server.store.submit_feedback(
                call_id,
                FeedbackPayload(score=score, solved=solved, tags=tags, comment=comment),
            )
        except NotFoundError:
            self._raise_api_error(HTTPStatus.NOT_FOUND, "call not found", trace_id)
            return
        except ConflictError as exc:
            self._raise_api_error(HTTPStatus.CONFLICT, str(exc), trace_id)
            return
        except BackendUnavailableError:
            self._raise_api_error(HTTPStatus.SERVICE_UNAVAILABLE, "database unavailable", trace_id)
            return

        payload = {
            "call_id": call_id,
            "accepted": True,
        }
        self._send_json(HTTPStatus.OK, payload)

    def _require_auth(self) -> None:
        trace_id = self.headers.get("X-Trace-Id") or uuid.uuid4().hex
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer ") or len(auth.strip()) <= len("Bearer "):
            raise APIError(
                status=HTTPStatus.UNAUTHORIZED,
                message="missing or invalid bearer token",
                trace_id=trace_id,
            )

    def _require_trace_id(self) -> str:
        trace_id = self.headers.get("X-Trace-Id", "").strip()
        if not trace_id:
            raise APIError(
                status=HTTPStatus.BAD_REQUEST,
                message="X-Trace-Id header is required",
                trace_id=uuid.uuid4().hex,
            )
        return trace_id

    def _read_json(self, required: bool) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length == 0:
            if required:
                raise APIError(
                    status=HTTPStatus.BAD_REQUEST,
                    message="request body is required",
                    trace_id=self.headers.get("X-Trace-Id") or uuid.uuid4().hex,
                )
            return {}

        body = self.rfile.read(length)
        try:
            parsed = json.loads(body.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise APIError(
                status=HTTPStatus.BAD_REQUEST,
                message="invalid json body",
                trace_id=self.headers.get("X-Trace-Id") or uuid.uuid4().hex,
                detail={"reason": str(exc)},
            ) from exc

        if not isinstance(parsed, dict):
            raise APIError(
                status=HTTPStatus.BAD_REQUEST,
                message="json body must be an object",
                trace_id=self.headers.get("X-Trace-Id") or uuid.uuid4().hex,
            )
        return parsed

    def _require_string(self, obj: dict[str, Any], key: str, trace_id: str | None = None) -> str:
        value = obj.get(key)
        if not isinstance(value, str) or not value.strip():
            raise APIError(
                status=HTTPStatus.BAD_REQUEST,
                message=f"{key} is required",
                trace_id=trace_id or self.headers.get("X-Trace-Id") or uuid.uuid4().hex,
            )
        return value

    def _raise_api_error(self, status: int, message: str, trace_id: str | None = None) -> None:
        raise APIError(status=status, message=message, trace_id=trace_id or uuid.uuid4().hex)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args: Any) -> None:
        # Keep logging concise while still exposing route-level access logs.
        super().log_message(fmt, *args)

    def _safe_execute(self, handler) -> None:
        try:
            handler()
        except APIError as exc:
            self._send_json(exc.status, exc.to_payload())
        except Exception:
            trace_id = self.headers.get("X-Trace-Id") if hasattr(self, "headers") else uuid.uuid4().hex
            payload = APIError(
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
                message="internal server error",
                trace_id=trace_id or uuid.uuid4().hex,
            ).to_payload()
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, payload)



def create_server(settings: Settings, store: RelationalStore) -> APIGatewayServer:
    return APIGatewayServer((settings.host, settings.port), settings, store)
