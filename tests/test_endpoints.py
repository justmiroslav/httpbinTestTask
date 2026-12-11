import json
from collections.abc import Callable

import httpx
import pytest


async def test_get_forwards_query_and_adds_patched(
    client: httpx.AsyncClient, mock_upstream: Callable[..., None]
) -> None:
    def upstream(request: httpx.Request) -> httpx.Response:
        echo = {"args": {}, "headers": {}, "origin": "1.2.3.4", "url": str(request.url)}
        return httpx.Response(200, json=echo | {"method": "GET"})

    mock_upstream(upstream)
    response = await client.get("/get?a=1&a=2&foo=bar&q=a%26b%3Dc&s=x+y%20z&empty=")

    assert response.status_code == 200
    body = response.json()
    assert body["url"] == "http://upstream/get?a=1&a=2&foo=bar&q=a%26b%3Dc&s=x+y%20z&empty="
    assert body["patched"] is True
    assert body["method"] == "GET"


@pytest.mark.parametrize("method", ["GET", "POST"])
async def test_client_address_is_forwarded(
    method: str, client: httpx.AsyncClient, mock_upstream: Callable[..., None]
) -> None:
    seen: list[str] = []

    def upstream(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["x-forwarded-for"])
        return httpx.Response(500)

    mock_upstream(upstream)
    await client.request(method, f"/{method.lower()}", json={})

    assert seen == ["127.0.0.1"]


@pytest.mark.parametrize("body", [b'[1.50,{"a":1,"a":null}]', b"null", b"1", b'"text"'])
async def test_post_forwards_any_json_unchanged(
    client: httpx.AsyncClient, mock_upstream: Callable[..., None], body: bytes
) -> None:
    def upstream(request: httpx.Request) -> httpx.Response:
        assert request.content == body
        echo = {"form": {}, "json": json.loads(request.content), "origin": "1.2.3.4"}
        return httpx.Response(200, json=echo)

    mock_upstream(upstream)
    response = await client.post("/post", content=body)

    assert response.status_code == 200
    assert response.json() == {"form": {}, "origin": "1.2.3.4", "json": json.loads(body)}


@pytest.mark.parametrize(
    "body",
    [
        b"{",
        b"NaN",
        b"1e999",
        b"[" * 100_000,
        "{}".encode("utf-16"),
        "{}".encode("utf-8-sig"),
        b'"\\ud800"',
    ],
    ids=["cut", "nan", "infinite", "too-deep", "utf-16", "bom", "lone-surrogate"],
)
async def test_post_rejects_invalid_json(
    client: httpx.AsyncClient, mock_upstream: Callable[..., None], body: bytes
) -> None:
    mock_upstream(lambda _: pytest.fail("the upstream must not be called"))

    response = await client.post("/post", content=body)

    assert response.status_code == 422


@pytest.mark.parametrize(("size", "status"), [(1024 * 1024, 200), (1024 * 1024 + 1, 413)])
async def test_post_body_size_limit(
    client: httpx.AsyncClient, mock_upstream: Callable[..., None], size: int, status: int
) -> None:
    mock_upstream(lambda _: httpx.Response(200, json={"form": {}, "json": "", "origin": "1"}))

    response = await client.post("/post", content=b'"' + b"x" * (size - 2) + b'"')

    assert response.status_code == status


@pytest.mark.parametrize("n", ["-1", "ten"])
async def test_stream_rejects_bad_size(
    client: httpx.AsyncClient, mock_upstream: Callable[..., None], n: str
) -> None:
    mock_upstream(lambda _: pytest.fail("the upstream must not be called"))

    response = await client.get(f"/stream/{n}")

    assert response.status_code == 422


async def test_html_replaces_only_the_word_so(
    client: httpx.AsyncClient, mock_upstream: Callable[..., None]
) -> None:
    mock_upstream(lambda _: httpx.Response(200, html="<p>So also: so, sooty and so.</p>"))

    response = await client.get("/html")

    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.text == "<p>So also: #so#, sooty and #so#.</p>"


@pytest.mark.usefixtures("local_upstream")
async def test_upstream_address_comes_from_the_environment(live_client: httpx.AsyncClient) -> None:
    response = await live_client.get("/html")

    assert response.text == "#so#"
