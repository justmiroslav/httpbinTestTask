from pydantic import HttpUrl
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    upstream_url: HttpUrl = HttpUrl("http://httpbin")
    upstream_timeout: float = 5.0
    upstream_connect_timeout: float = 2.0
    upstream_max_connections: int = 100
