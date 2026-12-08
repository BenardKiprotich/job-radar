import asyncio
import time
from collections.abc import Callable, Coroutine
from typing import Any

import httpx
import pytest
import respx

from job_radar.modules.sources.base import SourceError
from job_radar.modules.sources.http import HttpFetcher

URL = "https://example.com/data"


def run[T](coro_fn: Callable[[], Coroutine[Any, Any, T]]) -> T:
    return asyncio.run(coro_fn())


@respx.mock
def test_retries_then_succeeds() -> None:
    route = respx.get(URL).mock(
        side_effect=[
            httpx.Response(503),
            httpx.ConnectError("boom"),
            httpx.Response(200, json={"ok": 1}),
        ]
    )

    async def go() -> object:
        async with httpx.AsyncClient() as c:
            return await HttpFetcher(
                c, max_retries=3, backoff_seconds=0, host_delay_seconds=0
            ).get_json(URL)

    assert run(go) == {"ok": 1}
    assert route.call_count == 3


@respx.mock
def test_gives_up_after_retries() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(500))

    async def go() -> None:
        async with httpx.AsyncClient() as c:
            await HttpFetcher(c, max_retries=2, backoff_seconds=0, host_delay_seconds=0).get(URL)

    with pytest.raises(SourceError, match="Giving up"):
        run(go)
    assert route.call_count == 3


@respx.mock
def test_client_error_is_not_retried() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(404))

    async def go() -> None:
        async with httpx.AsyncClient() as c:
            await HttpFetcher(c, max_retries=3, backoff_seconds=0, host_delay_seconds=0).get(URL)

    with pytest.raises(SourceError, match="HTTP 404"):
        run(go)
    assert route.call_count == 1


@respx.mock
def test_per_host_delay_is_enforced() -> None:
    respx.get(URL).mock(return_value=httpx.Response(200, json={}))

    async def go() -> float:
        async with httpx.AsyncClient() as c:
            fetcher = HttpFetcher(c, max_retries=0, backoff_seconds=0, host_delay_seconds=0.2)
            started = time.perf_counter()
            await asyncio.gather(*(fetcher.get(URL) for _ in range(3)))
            return time.perf_counter() - started

    assert run(go) >= 0.39  # 3 requests => two enforced gaps of 0.2s
