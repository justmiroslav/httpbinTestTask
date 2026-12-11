import json
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from pydantic_core import from_json

from app.upstream import UpstreamClient

# Parsing a huge body would hold up the event loop
MAX_BODY_BYTES = 1024 * 1024
JSON_BODY_DOCS = {"requestBody": {"required": True, "content": {"application/json": {}}}}


async def get_upstream_client(request: Request) -> UpstreamClient:
    client: UpstreamClient = request.state.upstream_client
    return client


async def get_forwarded_headers(request: Request) -> dict[str, str]:
    # Without it httpbin reports the gateway's address as "origin"
    client = request.client
    return {"x-forwarded-for": client.host} if client else {}


async def get_json_body(request: Request) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY_BYTES:
            raise HTTPException(413, "body is too large")
    try:
        # The parser that reads httpbin's echo later: what it rejects here would be a 502 there
        value = from_json(bytes(body), allow_inf_nan=False)
        json.dumps(value, allow_nan=False)  # the parser reads 1e999 as infinity
    except ValueError as exc:
        raise HTTPException(422, "body must be valid JSON") from exc
    return bytes(body)


UpstreamClientDep = Annotated[UpstreamClient, Depends(get_upstream_client)]
JsonBodyDep = Annotated[bytes, Depends(get_json_body)]
ForwardedDep = Annotated[dict[str, str], Depends(get_forwarded_headers)]
