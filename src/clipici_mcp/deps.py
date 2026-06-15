"""Shared dependencies passed to every tool/resource: config + HTTP client +
the auth-key resolver and the stdio/http capability gate.

No `mcp` import — `ctx` is duck-typed so this stays unit-testable.
"""
from __future__ import annotations

from dataclasses import dataclass

from .client import ClipiciClient
from .config import Config
from .errors import ClipiciError


@dataclass
class Deps:
    config: Config
    client: ClipiciClient

    def resolve_api_key(self, ctx=None) -> str:
        """Pick the API key for this call.

        - http (remote/multi-tenant): use the inbound request's Authorization
          header so each caller acts as themselves; fall back to the env key.
        - stdio (local): use the env CLIPICI_API_KEY.
        """
        if self.config.is_http and ctx is not None:
            header = _bearer_from_ctx(ctx)
            if header:
                return header
        if self.config.api_key:
            return self.config.api_key
        raise ClipiciError(
            "Lipsește cheia API. Setează CLIPICI_API_KEY (clpc_live_…) sau trimite "
            "antetul Authorization: Bearer.",
            status=401,
        )

    def require_stdio(self, action: str) -> None:
        """Guard tools that touch the local filesystem (file_path / dest_path):
        those only work when the server runs locally over stdio."""
        if self.config.is_http:
            raise ClipiciError(
                f"{action} este disponibil doar când serverul MCP rulează local (stdio). "
                "Pe serverul găzduit (mcp.clipici.ro) folosește un URL public în loc de un "
                "fișier local, respectiv linkul de descărcare returnat.",
            )


def _bearer_from_ctx(ctx) -> str | None:
    """Best-effort extraction of the Authorization bearer from a FastMCP
    request context (only present under the Streamable-HTTP transport)."""
    try:
        request = ctx.request_context.request
        auth = request.headers.get("authorization") if request else None
    except Exception:
        return None
    if auth and auth.lower().startswith("bearer "):
        token = auth[7:].strip()
        return token or None
    return None
