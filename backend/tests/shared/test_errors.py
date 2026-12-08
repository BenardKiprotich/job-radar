from typing import Annotated

from fastapi import Depends, FastAPI, Query
from fastapi.testclient import TestClient

from job_radar.config.settings import Settings
from job_radar.main import create_app
from job_radar.shared.auth import require_api_key
from job_radar.shared.exceptions import NotFoundError
from tests.conftest import ListHandler


def _app(settings: Settings) -> FastAPI:
    app = create_app(settings)

    @app.get("/t/missing")
    def missing() -> None:
        raise NotFoundError("Job 42 not found")

    @app.get("/t/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    @app.get("/t/limit")
    def limit(n: Annotated[int, Query(le=100)]) -> int:
        return n

    @app.post("/t/protected", dependencies=[Depends(require_api_key)])
    def protected() -> dict[str, bool]:
        return {"ok": True}

    return app


def test_not_found_uses_error_envelope(settings: Settings) -> None:
    response = TestClient(_app(settings)).get("/t/missing")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "NOT_FOUND"
    assert error["message"] == "Job 42 not found"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_unknown_route_is_enveloped(settings: Settings) -> None:
    response = TestClient(_app(settings)).get("/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_validation_error_has_details(settings: Settings) -> None:
    response = TestClient(_app(settings)).get("/t/limit?n=1000")
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["loc"] == "query.n"


def test_unhandled_exception_hides_internals_and_is_logged(
    settings: Settings, http_logs: ListHandler
) -> None:
    client = TestClient(_app(settings), raise_server_exceptions=False)
    response = client.get("/t/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "secret internal detail" not in response.text
    assert "Traceback" not in response.text
    logged = [r for r in http_logs.records if r.getMessage() == "unhandled_exception"]
    assert logged
    assert logged[0].exc_info is not None
    assert logged[0].request_id == response.headers["X-Request-ID"]  # type: ignore[attr-defined]


def test_api_key_enforced_only_when_configured(settings: Settings) -> None:
    open_client = TestClient(_app(settings))
    assert open_client.post("/t/protected").status_code == 200

    locked = settings.model_copy(update={"api_key": "s3cret"})
    app = _app(locked)
    from job_radar.config.settings import get_settings

    app.dependency_overrides[get_settings] = lambda: locked
    client = TestClient(app)
    denied = client.post("/t/protected")
    assert denied.status_code == 401
    assert denied.json()["error"]["code"] == "UNAUTHORIZED"
    assert client.post("/t/protected", headers={"X-API-Key": "s3cret"}).status_code == 200
