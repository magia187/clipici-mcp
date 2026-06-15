"""Account & quota tools."""
from __future__ import annotations

from mcp.server.fastmcp import Context

from ..deps import Deps


def register(mcp, deps: Deps) -> None:
    @mcp.tool()
    async def clipici_whoami(*, ctx: Context) -> dict:
        """Return the authenticated Clipici account: email, plan, minutes used/limit,
        watermark brands, default caption preset, referral code, glossary terms.
        Use this first to confirm the API key works."""
        api_key = deps.resolve_api_key(ctx)
        return await deps.client.request_json("GET", "/api/auth/me", api_key=api_key)

    @mcp.tool()
    async def clipici_usage(*, ctx: Context) -> dict:
        """Return current usage/quota: minutes_used, minutes_limit, bonus_minutes,
        minutes_remaining, plan, upload_limit_mb. Check this before uploading a long
        video — processing is blocked (HTTP 402) when minutes_remaining hits 0."""
        api_key = deps.resolve_api_key(ctx)
        return await deps.client.request_json("GET", "/api/billing/usage", api_key=api_key)
