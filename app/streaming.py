import httpx
from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send


class UpstreamStreamingResponse(StreamingResponse):
    def __init__(self, upstream_response: httpx.Response) -> None:
        # No chunk_size: httpx would hold bytes back until that many had arrived
        super().__init__(
            upstream_response.aiter_bytes(),
            media_type=upstream_response.headers.get("content-type", "application/octet-stream"),
        )
        self._upstream_response = upstream_response

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            # Runs when the body is sent, the upstream fails or the client disconnects
            await self._upstream_response.aclose()
