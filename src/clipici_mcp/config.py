"""Runtime configuration, read from environment variables.

This module deliberately has NO dependency on the `mcp` SDK so it can be
imported and unit-tested standalone.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_API_URL = "https://api.clipici.ro"


@dataclass(frozen=True)
class Config:
    api_url: str
    api_key: str | None
    transport: str  # "stdio" | "http"
    http_host: str
    http_port: int

    @property
    def is_http(self) -> bool:
        return self.transport == "http"

    @property
    def is_stdio(self) -> bool:
        return not self.is_http


def load_config() -> Config:
    transport = os.environ.get("CLIPICI_TRANSPORT", "stdio").strip().lower()
    if transport not in ("stdio", "http"):
        transport = "stdio"
    return Config(
        api_url=os.environ.get("CLIPICI_API_URL", DEFAULT_API_URL).strip().rstrip("/")
        or DEFAULT_API_URL,
        api_key=(os.environ.get("CLIPICI_API_KEY") or "").strip() or None,
        transport=transport,
        http_host=os.environ.get("MCP_HTTP_HOST", "0.0.0.0").strip(),
        http_port=int(os.environ.get("MCP_HTTP_PORT", "9000")),
    )
