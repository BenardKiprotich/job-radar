import json
import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from job_radar.config.logging import JsonFormatter, RequestIdFilter
from job_radar.config.settings import Settings
from job_radar.main import create_app
from job_radar.shared.middleware import (
    REDACTED,
    redact_body_text,
    redact_headers,
    redact_json,
)
from tests.conftest import ListHandler


def _app(settings: Settings) -> FastAPI:
    app = create_app(settings)

    @app.post("/t/echo")
    def echo(payload: dict[str, object]) -> dict[str, object]:
        # Proves the body was re-injected for the endpoint after logging read it.
        return payload

    return app


def _by_message(handler: ListHandler, message: str) -> logging.LogRecord:
    return next(r for r in handler.records if r.getMessage() == message)


def test_generates_request_id_header(settings: Settings) -> None:
    response = TestClient(_app(settings)).get("/health")
    assert len(response.headers["X-Request-ID"]) == 32


def test_accepts_incoming_request_id(settings: Settings) -> None:
    response = TestClient(_app(settings)).get("/health", headers={"X-Request-ID": "abc-123"})
    assert response.headers["X-Request-ID"] == "abc-123"


def test_rejects_unsafe_request_id(settings: Settings) -> None:
    response = TestClient(_app(settings)).get(
        "/health", headers={"X-Request-ID": "bad id\twith space"}
    )
    assert response.headers["X-Request-ID"] != "bad id\twith space"


def test_request_and_response_logged_with_redaction(
    settings: Settings, http_logs: ListHandler
) -> None:
    body = {"user": "kip", "password": "hunter2", "nested": {"api_key": "k-123", "ok": 1}}
    response = TestClient(_app(settings)).post(
        "/t/echo?token=abc&page=2",
        json=body,
        headers={"Authorization": "Bearer top-secret", "X-API-Key": "key-999", "Cookie": "sid=1"},
    )
    assert response.json() == body  # endpoint still received the full body

    request = _by_message(http_logs, "request")
    assert request.headers["authorization"] == REDACTED  # type: ignore[attr-defined]
    assert request.headers["x-api-key"] == REDACTED  # type: ignore[attr-defined]
    assert request.headers["cookie"] == REDACTED  # type: ignore[attr-defined]
    assert request.query == {"token": REDACTED, "page": "2"}  # type: ignore[attr-defined]
    logged_body = json.loads(request.body)  # type: ignore[attr-defined]
    assert logged_body["password"] == REDACTED
    assert logged_body["nested"]["api_key"] == REDACTED
    assert logged_body["user"] == "kip"

    resp = _by_message(http_logs, "response")
    assert resp.status_code == 200  # type: ignore[attr-defined]
    assert isinstance(resp.duration_ms, float)  # type: ignore[attr-defined]
    assert json.loads(resp.body)["password"] == REDACTED  # type: ignore[attr-defined]
    for record in http_logs.records:
        assert "hunter2" not in record.getMessage()
        assert "top-secret" not in str(record.__dict__)


def test_large_body_is_truncated(settings: Settings, http_logs: ListHandler) -> None:
    small = settings.model_copy(update={"log_body_max_bytes": 50})
    TestClient(_app(small)).post("/t/echo", json={"text": "x" * 500})
    request = _by_message(http_logs, "request")
    assert request.body_truncated is True  # type: ignore[attr-defined]
    assert len(request.body) <= 50  # type: ignore[attr-defined]


def test_health_and_docs_bodies_not_logged(settings: Settings, http_logs: ListHandler) -> None:
    TestClient(_app(settings)).get("/health")
    response_record = _by_message(http_logs, "response")
    assert not hasattr(response_record, "body")


def test_redaction_helpers() -> None:
    assert redact_json({"Password": "x", "a": [{"secret": "y"}]}) == {
        "Password": REDACTED,
        "a": [{"secret": REDACTED}],
    }
    # Truncated (invalid) JSON still gets pattern-based redaction.
    assert "abc" not in redact_body_text('{"token": "abc", "other": "val')
    assert redact_headers({"Set-Cookie": "a=b", "Accept": "*/*"}) == {
        "Set-Cookie": REDACTED,
        "Accept": "*/*",
    }


def test_json_formatter_includes_request_id_and_extras() -> None:
    record = logging.LogRecord("job_radar.x", logging.INFO, "f.py", 1, "hello", (), None)
    record.employer = "acme"
    RequestIdFilter().filter(record)
    payload = json.loads(JsonFormatter().format(record))
    assert payload["message"] == "hello"
    assert payload["employer"] == "acme"
    assert {"timestamp", "level", "logger", "request_id"} <= payload.keys()
