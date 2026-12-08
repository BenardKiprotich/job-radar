import pytest
from fastapi.testclient import TestClient

from job_radar.config.settings import Settings
from job_radar.main import create_app


def _preflight(settings: Settings, origin: str) -> str | None:
    client = TestClient(create_app(settings))
    response = client.options(
        "/api/v1/employers",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )
    value = response.headers.get("access-control-allow-origin")
    return str(value) if value is not None else None


@pytest.mark.parametrize(
    "origin",
    [
        "http://192.168.1.50:3000",
        "http://10.206.136.66:3000",
        "http://172.20.4.9:3000",
        "http://laptop.local:3000",
    ],
)
def test_private_network_origins_are_allowed_only_in_lan_mode(origin: str) -> None:
    assert _preflight(Settings(cors_allow_lan=True), origin) == origin
    assert _preflight(Settings(cors_allow_lan=False), origin) is None


@pytest.mark.parametrize(
    "origin",
    [
        "http://evil.example.com",
        "https://192.168.1.50:3000",
        "http://172.32.0.1:3000",
        "http://8.8.8.8:3000",
    ],
)
def test_other_origins_stay_blocked_in_lan_mode(origin: str) -> None:
    assert _preflight(Settings(cors_allow_lan=True), origin) is None
