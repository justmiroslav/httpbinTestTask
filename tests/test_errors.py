import asyncio
from collections.abc import Callable

import httpx
import pytest


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/get"), ("POST", "/post"), ("GET", "/html"), ("GET", "/stream/10")],
)
async def test_unavailable_upstream_is_502(
    client: httpx.AsyncClient, mock_upstream: Callable[..., None], method: str, path: str
) -> None:
    def refuse(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    mock_upstream(refuse)
    response = await client.request(method, path, json={})

    assert response.status_code == 502


async def test_slow_upstream_is_504(
    client: httpx.AsyncClient, mock_upstream: Callable[..., None]
) -> None:
    def hang(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("no answer")

    mock_upstream(hang)
    response = await client.get("/get")

    assert response.status_code == 504


@pytest.mark.parametrize("path", ["/get", "/stream/10"])
async def test_upstream_error_status_is_502(
    client: httpx.AsyncClient, mock_upstream: Callable[..., None], path: str
) -> None:
    mock_upstream(lambda _: httpx.Response(500))

    response = await client.get(path)

    assert response.status_code == 502
    assert response.json() == {"detail": "upstream returned status 500"}


async def test_unexpected_upstream_body_is_502(
    client: httpx.AsyncClient, mock_upstream: Callable[..., None]
) -> None:
    mock_upstream(lambda _: httpx.Response(200, text="<html>"))

    response = await client.get("/get")

    assert response.status_code == 502


@pytest.mark.usefixtures("local_upstream")
async def test_configured_timeout_applies(live_client: httpx.AsyncClient) -> None:
    async with asyncio.timeout(3):
        response = await live_client.get("/get")

    assert response.status_code == 504


@pytest.mark.usefixtures("local_upstream")
async def test_silence_mid_stream_breaks_the_response(live_client: httpx.AsyncClient) -> None:
    async with asyncio.timeout(3):
        with pytest.raises(httpx.RemoteProtocolError):
            await live_client.get("/stream/0")


@pytest.mark.usefixtures("local_upstream")
async def test_open_streams_do_not_starve_other_endpoints(live_client: httpx.AsyncClient) -> None:
    async with asyncio.timeout(5), live_client.stream("GET", "/stream/1") as first:
        received = first.aiter_raw()  # kept: a dropped iterator closes the response
        await anext(received)  # the only streaming connection is now taken

        second = await live_client.get("/stream/1")
        other = await live_client.get("/html")

    assert second.status_code == 503
    assert other.status_code == 200
