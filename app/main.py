from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from app.config import Settings
from app.routes import router
from app.upstream import UpstreamClient


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[dict[str, UpstreamClient]]:
    settings = Settings()
    connect = settings.upstream_connect_timeout
    timeout = httpx.Timeout(settings.upstream_timeout, connect=connect, pool=connect)
    limits = httpx.Limits(max_connections=settings.upstream_max_connections)

    def new_http() -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=str(settings.upstream_url), timeout=timeout, limits=limits
        )

    # Streams have their own pool: a slow reader holds a connection for the whole download
    async with new_http() as http, new_http() as streams:
        # What is yielded here is readable in every request as request.state
        yield {"upstream_client": UpstreamClient(http, streams)}


app = FastAPI(title="httpbin gateway", lifespan=lifespan)
app.include_router(router)
