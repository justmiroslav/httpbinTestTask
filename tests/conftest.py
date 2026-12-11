import asyncio
import contextlib
from collections.abc import AsyncIterator, Callable, Iterator

import httpx
import pytest
import uvicorn

from app.dependencies import get_upstream_client
from app.main import app
from app.upstream import UpstreamClient


@pytest.fixture
def mock_upstream() -> Iterator[Callable[..., None]]:
    def mock(handler: Callable[[httpx.Request], httpx.Response]) -> None:
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://upstream")
        app.dependency_overrides[get_upstream_client] = lambda: UpstreamClient(http, http)

    yield mock
    app.dependency_overrides.clear()


async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    path = (await reader.readuntil(b"\r\n\r\n")).split()[1]
    with contextlib.suppress(ConnectionError):
        if path == b"/html":
            writer.write(b"HTTP/1.1 200 OK\r\ncontent-length: 2\r\nconnection: close\r\n\r\nso")
        elif path == b"/stream-bytes/0":
            writer.write(b"HTTP/1.1 200 OK\r\ncontent-length: 1000000\r\n\r\n")
            await reader.read()  # silent after the headers
        elif path.startswith(b"/stream-bytes/"):
            writer.write(b"HTTP/1.1 200 OK\r\ncontent-length: 1000000\r\n\r\n")
            while not reader.at_eof():
                writer.write(b"x")
                await writer.drain()
                await asyncio.sleep(0.05)
        else:
            await reader.read()  # stays silent until the gateway gives up
    writer.close()


@pytest.fixture
async def local_upstream(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[None]:
    async with await asyncio.start_server(serve, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        monkeypatch.setenv("UPSTREAM_URL", f"http://127.0.0.1:{port}")
        monkeypatch.setenv("UPSTREAM_TIMEOUT", "0.5")
        monkeypatch.setenv("UPSTREAM_CONNECT_TIMEOUT", "0.2")
        monkeypatch.setenv("UPSTREAM_MAX_CONNECTIONS", "1")
        yield


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app)
    async with httpx.AsyncClient(transport=transport, base_url="http://gateway") as client:
        yield client


@pytest.fixture
async def live_client() -> AsyncIterator[httpx.AsyncClient]:
    server = uvicorn.Server(
        uvicorn.Config(app, port=0, log_level="critical", timeout_graceful_shutdown=1)
    )
    task = asyncio.create_task(server.serve())
    while not server.started:
        assert not task.done(), "the test server did not start"
        await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
        yield client
    server.should_exit = True
    await task
