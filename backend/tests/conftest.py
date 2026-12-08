"""Shared fixtures. Tests run against a real PostgreSQL (docker compose `db` service)."""

import logging
import os
from collections.abc import Iterator
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from job_radar.config.database import get_db
from job_radar.config.settings import Settings, get_settings
from job_radar.main import create_app

# The developer's real .env holds SMTP credentials: tests must never pick them up or send mail.
for _name in (
    "SMTP_HOST", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM", "NOTIFY_EMAIL_TO",
):  # fmt: skip
    os.environ[f"JOBRADAR_{_name}"] = ""
os.environ["JOBRADAR_NOTIFY_EMAIL"] = "false"
os.environ["JOBRADAR_NOTIFY_MIN_SCORE"] = "0"

TEST_DB_URL = os.environ.get(
    "JOBRADAR_TEST_DATABASE_URL",
    "postgresql+psycopg://jobradar:jobradar@localhost:5432/jobradar_test",
)


@pytest.fixture(scope="session")
def engine() -> Iterator[Any]:
    """Creates the test database if missing and migrates it with Alembic (no create_all)."""
    url = make_url(TEST_DB_URL)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database}
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", TEST_DB_URL)
    command.upgrade(cfg, "head")

    eng = create_engine(TEST_DB_URL)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Any) -> Iterator[Session]:
    """A session whose changes are wiped after each test (tables truncated)."""
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        yield session
    with engine.begin() as conn:
        tables = conn.execute(
            text(
                "SELECT string_agg(format('%I', tablename), ', ') FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
            )
        ).scalar()
        if tables:
            conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def settings(tmp_path: Any) -> Settings:
    return Settings(log_dir=tmp_path / "logs", api_key="", database_url=TEST_DB_URL)


@pytest.fixture
def client(settings: Settings, db: Session) -> Iterator[TestClient]:
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: db
    # raise_server_exceptions=False: behave like a real server and return the 500 response.
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


class ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@pytest.fixture
def http_logs() -> Iterator[ListHandler]:
    """Captures records emitted by the request/response logging middleware."""
    handler = ListHandler()
    logger = logging.getLogger("job_radar.http")
    logger.addHandler(handler)
    yield handler
    logger.removeHandler(handler)


@pytest.fixture
def no_age_limit(db: Session) -> None:
    """Disables the 'stale undated posting' rule for tests that need every fixture job kept."""
    from job_radar.shared.preferences import MAX_UNDATED_AGE_DAYS, set_override

    set_override(db, MAX_UNDATED_AGE_DAYS, 0)
    db.commit()


@pytest.fixture(autouse=True)
def no_default_cv(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests start without the packaged CV, so "no CV saved" is the baseline."""
    monkeypatch.setattr("job_radar.shared.preferences.default_cv_text", lambda: None)


@pytest.fixture(autouse=True)
def no_real_mail(monkeypatch: pytest.MonkeyPatch) -> None:
    """Belt and braces: opening an SMTP connection in a test is always a bug."""

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("tests must not open SMTP connections")

    monkeypatch.setattr("smtplib.SMTP", refuse)
