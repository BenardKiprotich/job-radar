"""Alembic environment. The DB URL comes from Settings unless set on the Alembic config."""

from alembic import context
from sqlalchemy import create_engine, pool

from job_radar.config.settings import get_settings

# Import every module's models here so their tables are registered on Base.metadata.
from job_radar.modules.ai import models as _ai  # noqa: F401
from job_radar.modules.apply import models as _apply  # noqa: F401
from job_radar.modules.discovery import models as _discovery  # noqa: F401
from job_radar.modules.employers import models as _employers  # noqa: F401
from job_radar.modules.hunt import models as _hunt  # noqa: F401
from job_radar.modules.ingestion import models as _ingestion  # noqa: F401
from job_radar.modules.jobs import models as _jobs  # noqa: F401
from job_radar.modules.notifications import models as _notifications  # noqa: F401
from job_radar.modules.searches import models as _searches  # noqa: F401
from job_radar.shared import preferences as _preferences  # noqa: F401
from job_radar.shared.base import Base

config = context.config
target_metadata = Base.metadata


def _url() -> str:
    return config.get_main_option("sqlalchemy.url") or get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
