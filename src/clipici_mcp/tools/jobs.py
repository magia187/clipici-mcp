"""Job status & polling tools."""
from __future__ import annotations

import asyncio

from mcp.server.fastmcp import Context

from ..deps import Deps

_TERMINAL = ("done", "failed")


def register(mcp, deps: Deps) -> None:
    @mcp.tool()
    async def clipici_list_jobs(
        page: int = 1, status: str | None = None, *, ctx: Context
    ) -> dict:
        """List your jobs (newest first), paginated. Optional status filter:
        pending|transcribing|analyzing|cutting|captioning|done|failed.
        Returns {jobs, total, page, limit}."""
        api_key = deps.resolve_api_key(ctx)
        params = {"page": page}
        if status:
            params["status"] = status
        return await deps.client.request_json(
            "GET", "/api/jobs", api_key=api_key, params=params
        )

    @mcp.tool()
    async def clipici_get_job(job_id: str, *, ctx: Context) -> dict:
        """Get a job's full detail, including its clips once processing is done."""
        api_key = deps.resolve_api_key(ctx)
        return await deps.client.request_json("GET", f"/api/jobs/{job_id}", api_key=api_key)

    @mcp.tool()
    async def clipici_wait_for_job(
        job_id: str, timeout_sec: int = 900, poll_interval: float = 5.0, *, ctx: Context
    ) -> dict:
        """Poll a job until it finishes (status done/failed) or timeout_sec elapses,
        emitting live progress to the client. Clip generation takes minutes, so call
        this AFTER clipici_create_clips and allow a long tool timeout. Returns the
        final progress payload (or {status:"timeout"} if it ran out of time)."""
        api_key = deps.resolve_api_key(ctx)
        waited = 0.0
        last: dict = {}
        while waited < timeout_sec:
            last = await deps.client.request_json(
                "GET", f"/api/jobs/{job_id}/progress", api_key=api_key
            )
            last = last or {}
            pct = last.get("progress") or 0
            message = last.get("message") or ""
            try:
                await ctx.report_progress(progress=float(max(pct, 0)), total=100.0)
                if message:
                    await ctx.info(message)
            except Exception:
                pass
            if last.get("status") in _TERMINAL:
                return last
            await asyncio.sleep(poll_interval)
            waited += poll_interval
        return {
            "status": "timeout",
            "message": f"Jobul nu s-a terminat în {timeout_sec}s — verifică din nou cu clipici_get_job.",
            **last,
        }
