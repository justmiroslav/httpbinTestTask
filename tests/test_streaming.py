import asyncio
from collections.abc import AsyncIterator, Callable

import httpx
import pytest


class UpstreamBody(httpx.AsyncByteStream):
    def __init__(self, chunks: AsyncIterator[bytes]) -> None:
        self.chunks = chunks
        self.closed = asyncio.Event()

    def __aiter__(self) -> AsyncIterator[bytes]:
        return self.chunks

    async def aclose(self) -> None:
        await asyncio.sleep(0)  # closing a real connection awaits too
        self.closed.set()


async def test_client_gets_first_bytes_before_upstream_finishes(
    live_client: httpx.AsyncClient, mock_upstream: Callable[..., None]
) -> None:
    release = asyncio.Event()

    async def chunks() -> AsyncIterator[bytes]:
        yield b"first"
        await release.wait()
        yield b"second"

    body = UpstreamBody(chunks())

    def upstream(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/stream-bytes/11"
        assert request.headers["accept-encoding"] == "identity"
        return httpx.Response(200, stream=body)

    mock_upstream(upstream)

    async with asyncio.timeout(5), live_client.stream("GET", "/stream/11") as response:
        received = response.aiter_raw()
        assert await anext(received) == b"first"  # the upstream is still paused here
        release.set()
        assert await anext(received) == b"second"


async def test_client_disconnect_closes_upstream(
    live_client: httpx.AsyncClient, mock_upstream: Callable[..., None]
) -> None:
    async def endless() -> AsyncIterator[bytes]:
        while True:
            yield b"x" * 1024
            await asyncio.sleep(0.01)

    body = UpstreamBody(endless())
    mock_upstream(lambda _: httpx.Response(200, stream=body))

    async with live_client.stream("GET", "/stream/1") as response:
        await anext(response.aiter_raw())

    async with asyncio.timeout(5):
        await body.closed.wait()


async def test_upstream_failure_mid_stream_breaks_the_response(
    live_client: httpx.AsyncClient, mock_upstream: Callable[..., None]
) -> None:
    async def broken() -> AsyncIterator[bytes]:
        yield b"part"
        raise httpx.ReadError("connection lost")

    body = UpstreamBody(broken())
    mock_upstream(lambda _: httpx.Response(200, stream=body))

    async with asyncio.timeout(5):
        with pytest.raises(httpx.RemoteProtocolError):
            await live_client.get("/stream/10")

    assert body.closed.is_set()
