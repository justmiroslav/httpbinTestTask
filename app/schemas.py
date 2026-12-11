import logging
from typing import Self

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError

logger = logging.getLogger("uvicorn.error")


class UpstreamModel(BaseModel):
    @classmethod
    def from_upstream(cls, response: httpx.Response) -> Self:
        try:
            return cls.model_validate_json(response.content)
        except ValidationError as exc:
            logger.warning("upstream request %s returned an unexpected body", response.url.path)
            raise HTTPException(502, "upstream returned an unexpected body") from exc


class GetResponse(UpstreamModel):
    model_config = ConfigDict(extra="allow")

    args: dict[str, str | list[str]]
    headers: dict[str, str]
    origin: str
    url: str
    patched: bool = False


class PostResponse(UpstreamModel):
    form: dict[str, str | list[str]]
    origin: str
    # "json" is already a BaseModel method name, hence the alias
    received_json: JsonValue = Field(alias="json")
