"""Polite HTTP client wrapper: retries with backoff, per-host delay, DEBUG request logging."""

import asyncio
import logging
import time
from typing import Any
from urllib.parse import urlsplit

import httpx

from job_radar.modules.sources.base import SourceError

logger = logging.getLogger(__name__)

_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class HttpFetcher:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        max_retries: int = 3,
        backoff_seconds: float = 0.5,
        host_delay_seconds: float = 1.0,
    ) -> None:
        self._client = client
        self._max_retries = max_retries
        self._backoff = backoff_seconds
        self._host_delay = host_delay_seconds
        self._locks: dict[str, asyncio.Lock] = {}
        self._last_request: dict[str, float] = {}

    async def _wait_for_host(self, host: str) -> None:
        """Keeps at least `host_delay_seconds` between request starts to the same host."""
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            loop = asyncio.get_running_loop()
            wait = self._last_request.get(host, float("-inf")) + self._host_delay - loop.time()
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request[host] = loop.time()

    async def get(
        self, url: str, *, params: dict[str, Any] | None = None, raise_on_error: bool = True
    ) -> httpx.Response:
        return await self._request("GET", url, params=params, raise_on_error=raise_on_error)

    async def post_json(
        self, url: str, body: dict[str, Any], headers: dict[str, str] | None = None
    ) -> Any:
        """POST a JSON body and return the decoded JSON response (same retry/delay rules)."""
        response = await self._request("POST", url, json_body=body, headers=headers)
        try:
            return response.json()
        except ValueError as exc:
            raise SourceError(f"Invalid JSON from {url}") from exc

    async def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        raise_on_error: bool = True,
    ) -> httpx.Response:
        parts = urlsplit(url)
        # Query strings are left out of the log line on purpose.
        loggable = f"{parts.scheme}://{parts.netloc}{parts.path}"
        last_problem = "unknown error"
        for attempt in range(self._max_retries + 1):
            await self._wait_for_host(parts.netloc)
            started = time.perf_counter()
            try:
                response = await self._client.request(
                    method, url, params=params, json=json_body, headers=headers
                )
            except httpx.TransportError as exc:
                last_problem = f"{type(exc).__name__}: {exc}"
                logger.debug(
                    "scrape_request_failed", extra={"url": loggable, "error": last_problem}
                )
            else:
                logger.debug(
                    "scrape_request",
                    extra={
                        "url": loggable,
                        "status_code": response.status_code,
                        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    },
                )
                last_problem = f"HTTP {response.status_code}"
                if response.status_code not in _RETRYABLE_STATUS:
                    if response.status_code >= 400 and raise_on_error:
                        raise SourceError(f"HTTP {response.status_code} from {loggable}")
                    return response
                if attempt == self._max_retries and not raise_on_error:
                    return response
            if attempt < self._max_retries:
                await asyncio.sleep(self._backoff * 2**attempt)
        raise SourceError(
            f"Giving up on {loggable} after {self._max_retries + 1} attempts ({last_problem})"
        )

    async def get_json(self, url: str, *, params: dict[str, Any] | None = None) -> Any:
        response = await self.get(url, params=params)
        try:
            return response.json()
        except ValueError as exc:
            raise SourceError(f"Invalid JSON from {url}") from exc
