import re
from typing import Annotated

from fastapi import APIRouter, Path, Request
from fastapi.responses import HTMLResponse, StreamingResponse

from app.dependencies import JSON_BODY_DOCS, ForwardedDep, JsonBodyDep, UpstreamClientDep
from app.schemas import GetResponse, PostResponse
from app.streaming import UpstreamStreamingResponse

router = APIRouter()


@router.get("/get")
async def get(request: Request, client: UpstreamClientDep, forwarded: ForwardedDep) -> GetResponse:
    result = await client.get(request.url.query, forwarded)
    result.patched = True
    return result


@router.post("/post", openapi_extra=JSON_BODY_DOCS)
async def post(
    body: JsonBodyDep, client: UpstreamClientDep, forwarded: ForwardedDep
) -> PostResponse:
    return await client.post(body, forwarded)


@router.get("/html", response_class=HTMLResponse)
async def html(client: UpstreamClientDep) -> HTMLResponse:
    page = await client.html()
    return HTMLResponse(re.sub(r"\bso\b", "#so#", page))


@router.get("/stream/{n}", response_class=StreamingResponse)
async def stream(
    n: Annotated[int, Path(ge=0)], client: UpstreamClientDep
) -> UpstreamStreamingResponse:
    return UpstreamStreamingResponse(await client.stream_bytes(n))
