"""Request id + request/response logging.

Design choice: a *pure ASGI* middleware rather than Starlette's `BaseHTTPMiddleware`.
BaseHTTPMiddleware wraps the response in a stream and has known problems with streaming
responses, background tasks and contextvars; a pure ASGI middleware sees the raw
receive/send messages, so we can tee bodies without delaying or consuming them.
"""

import json
import logging
import re
import time
import uuid
from collections.abc import Mapping
from typing import Any

from starlette.datastructures import Headers, MutableHeaders, QueryParams
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from job_radar.config.logging import request_id_ctx
from job_radar.shared.exceptions import internal_error_response

logger = logging.getLogger("job_radar.http")

REDACTED = "***REDACTED***"
SENSITIVE_HEADERS = {"authorization", "x-api-key", "cookie", "set-cookie"}
SENSITIVE_FIELDS = {"password", "token", "api_key", "secret"}
# Bodies of these paths are never logged (noisy / not useful).
SKIP_BODY_PREFIXES = ("/docs", "/redoc", "/openapi.json", "/health")

_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
# Fallback for bodies that are not valid JSON (e.g. cut off by truncation).
_SECRET_PAIR = re.compile(
    r'("(?:' + "|".join(SENSITIVE_FIELDS) + r')"\s*:\s*)("(?:[^"\\]|\\.)*"|[^,}\s]+)', re.IGNORECASE
)
# Request bodies larger than this are not buffered up-front (logged as skipped).
MAX_REQUEST_BUFFER = 1024 * 1024


def redact_headers(headers: Mapping[str, str]) -> dict[str, str]:
    return {k: (REDACTED if k.lower() in SENSITIVE_HEADERS else v) for k, v in headers.items()}


def redact_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: (REDACTED if str(k).lower() in SENSITIVE_FIELDS else redact_json(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact_json(v) for v in value]
    return value


def redact_body_text(text: str) -> str:
    """Redact secrets in a body string: structurally if JSON, otherwise by pattern."""
    try:
        return json.dumps(redact_json(json.loads(text)), ensure_ascii=False)
    except ValueError:
        return _SECRET_PAIR.sub(lambda m: f'{m.group(1)}"{REDACTED}"', text)


def _redact_query(params: QueryParams) -> dict[str, str]:
    return {k: (REDACTED if k.lower() in SENSITIVE_FIELDS else v) for k, v in params.items()}


def _is_loggable_content_type(content_type: str | None) -> bool:
    if not content_type:
        return False
    media = content_type.split(";")[0].strip().lower()
    if media == "text/event-stream":  # streaming; never capture
        return False
    return media == "application/json" or media.endswith("+json") or media.startswith("text/")


def _body_fields(raw: bytes, limit: int) -> dict[str, Any]:
    """Redact, then truncate to `limit` bytes. Redaction first so a secret can't survive a cut."""
    text = redact_body_text(raw.decode("utf-8", errors="replace"))
    encoded = text.encode("utf-8")
    if len(encoded) > limit:
        return {"body": encoded[:limit].decode("utf-8", errors="ignore"), "body_truncated": True}
    return {"body": text, "body_truncated": False}


class RequestLoggingMiddleware:
    def __init__(self, app: ASGIApp, *, max_body_bytes: int = 4096) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        req_headers = Headers(scope=scope)
        incoming = req_headers.get("x-request-id")
        request_id = (
            incoming if incoming and _VALID_REQUEST_ID.match(incoming) else uuid.uuid4().hex
        )
        token = request_id_ctx.set(request_id)
        started = time.perf_counter()
        path: str = scope["path"]
        method: str = scope["method"]
        capture_bodies = not path.startswith(SKIP_BODY_PREFIXES)

        response: dict[str, Any] = {
            "status": 500,
            "headers": {},
            "body": bytearray(),
            "capture": False,
        }
        response_started = False

        try:
            receive, request_body = await self._read_request_body(
                req_headers, receive, capture_bodies
            )
            request_fields: dict[str, Any] = {
                "method": method,
                "path": path,
                "query": _redact_query(QueryParams(scope.get("query_string", b""))),
                "client_ip": scope["client"][0] if scope.get("client") else None,
                "user_agent": req_headers.get("user-agent"),
                "headers": redact_headers(req_headers),
            }
            if request_body is not None:
                request_fields.update(_body_fields(request_body, self.max_body_bytes))
            logger.info("request", extra=request_fields)

            async def send_wrapper(message: Message) -> None:
                nonlocal response_started
                if message["type"] == "http.response.start":
                    response_started = True
                    headers = MutableHeaders(scope=message)
                    headers["X-Request-ID"] = request_id
                    response["status"] = message["status"]
                    response["headers"] = redact_headers(headers)
                    response["capture"] = capture_bodies and _is_loggable_content_type(
                        headers.get("content-type")
                    )
                elif message["type"] == "http.response.body" and response["capture"]:
                    buf: bytearray = response["body"]
                    # Keep only a bounded prefix (+1 byte so truncation is detectable).
                    room = self.max_body_bytes * 4 + 1 - len(buf)
                    if room > 0:
                        buf.extend(message.get("body", b"")[:room])
                await send(message)  # forwarded immediately: streaming is unaffected

            try:
                await self.app(scope, receive, send_wrapper)
            except Exception:
                logger.exception("unhandled_exception", extra={"method": method, "path": path})
                if response_started:
                    raise  # headers already sent; let the server abort the connection
                await internal_error_response()(scope, receive, send_wrapper)
        finally:
            fields: dict[str, Any] = {
                "method": method,
                "path": path,
                "status_code": response["status"],
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                "headers": response["headers"],
            }
            if response["capture"] and response["body"]:
                fields.update(_body_fields(bytes(response["body"]), self.max_body_bytes))
            logger.info("response", extra=fields)
            request_id_ctx.reset(token)

    @staticmethod
    async def _read_request_body(
        headers: Headers, receive: Receive, capture: bool
    ) -> tuple[Receive, bytes | None]:
        """Reads the body for logging and returns a `receive` that replays it to the app.

        Only small JSON/text bodies are buffered; anything else passes through untouched.
        """
        if not capture or not _is_loggable_content_type(headers.get("content-type")):
            return receive, None
        length = headers.get("content-length")
        if length is None or not length.isdigit() or int(length) > MAX_REQUEST_BUFFER:
            return receive, None

        chunks: list[bytes] = []
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return receive, None
            chunks.append(message.get("body", b""))
            more = message.get("more_body", False)
        body = b"".join(chunks)

        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()  # afterwards: real receive (gives http.disconnect)

        return replay, body
