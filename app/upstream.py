import logging

import httpx
from fastapi import HTTPException

from app.schemas import GetResponse, PostResponse

logger = logging.getLogger("uvicorn.error")


class UpstreamClient:
    def __init__(self, http: httpx.AsyncClient, streams: httpx.AsyncClient) -> None:
        self._http = http
        self._streams = streams

    async def get(self, query: str, forwarded: dict[str, str]) -> GetResponse:
        # In the URL, not params=: httpx would re-encode the query
        request = self._http.build_request("GET", f"/get?{query}", headers=forwarded)
        return GetResponse.from_upstream(await self._send(request))

    async def post(self, body: bytes, forwarded: dict[str, str]) -> PostResponse:
        headers = {"content-type": "application/json", **forwarded}
        request = self._http.build_request("POST", "/post", content=body, headers=headers)
        return PostResponse.from_upstream(await self._send(request))

    async def html(self) -> str:
        response = await self._send(self._http.build_request("GET", "/html"))
        return response.text

    async def stream_bytes(self, n: int) -> httpx.Response:
        request = self._streams.build_request(
            "GET", f"/stream-bytes/{n}", headers={"accept-encoding": "identity"}
        )
        return await self._send(request, stream=True)

    async def _send(self, request: httpx.Request, *, stream: bool = False) -> httpx.Response:
        http = self._streams if stream else self._http
        try:
            response = await http.send(request, stream=stream)
        except httpx.HTTPError as exc:
            logger.warning("upstream request %s failed: %r", request.url.path, exc)
            # PoolTimeout is a TimeoutException too, but here it is the gateway that is full
            if isinstance(exc, httpx.PoolTimeout):
                raise HTTPException(503, "gateway is busy, try again later") from exc
            if isinstance(exc, httpx.TimeoutException):
                raise HTTPException(504, "upstream timed out") from exc
            raise HTTPException(502, "upstream request failed") from exc
        if not response.is_success:
            await response.aclose()
            logger.warning(
                "upstream request %s returned %s", request.url.path, response.status_code
            )
            raise HTTPException(502, f"upstream returned status {response.status_code}")
        return response
