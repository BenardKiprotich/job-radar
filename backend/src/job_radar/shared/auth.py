"""Optional static API-key protection for write/admin/ingestion endpoints."""

import secrets
from typing import Annotated

from fastapi import Depends
from fastapi.security import APIKeyHeader

from job_radar.config.settings import Settings, get_settings
from job_radar.shared.exceptions import UnauthorizedError

# Declaring the scheme is what makes Swagger show the "Authorize" button.
_api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="Static API key. Only enforced when JOBRADAR_API_KEY is set on the server.",
)


def require_api_key(
    provided: Annotated[str | None, Depends(_api_key_header)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Dependency: `dependencies=[Depends(require_api_key)]` on protected routers/routes."""
    if not settings.api_key:
        return  # auth disabled
    if provided is None or not secrets.compare_digest(provided, settings.api_key):
        raise UnauthorizedError("Missing or invalid API key.")
