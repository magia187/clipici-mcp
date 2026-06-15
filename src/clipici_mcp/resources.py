"""Read-only resources mirroring the GET endpoints, so MCP clients can browse
Clipici state without a tool call. These use the configured API key (resources
have no per-request auth context), so they're aimed at local/stdio use."""
from __future__ import annotations

import json

from .deps import Deps


def register(mcp, deps: Deps) -> None:
    @mcp.resource("clipici://jobs")
    async def jobs_index() -> str:
        api_key = deps.resolve_api_key(None)
        data = await deps.client.request_json("GET", "/api/jobs", api_key=api_key)
        return json.dumps(data, ensure_ascii=False, indent=2)

    @mcp.resource("clipici://jobs/{job_id}")
    async def job_detail(job_id: str) -> str:
        api_key = deps.resolve_api_key(None)
        data = await deps.client.request_json("GET", f"/api/jobs/{job_id}", api_key=api_key)
        return json.dumps(data, ensure_ascii=False, indent=2)

    @mcp.resource("clipici://clips/{clip_id}")
    async def clip_detail(clip_id: str) -> str:
        api_key = deps.resolve_api_key(None)
        data = await deps.client.request_json("GET", f"/api/clips/{clip_id}", api_key=api_key)
        return json.dumps(data, ensure_ascii=False, indent=2)

    @mcp.resource("clipici://clips/{clip_id}/captions.srt")
    async def clip_captions(clip_id: str) -> str:
        api_key = deps.resolve_api_key(None)
        return await deps.client.request_text(
            "GET", f"/api/clips/{clip_id}/subtitles.srt", api_key=api_key
        )
