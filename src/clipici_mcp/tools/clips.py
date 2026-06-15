"""Clip read & download tools."""
from __future__ import annotations

from pathlib import Path

from mcp.server.fastmcp import Context

from ..deps import Deps
from ..errors import ClipiciError


def _opt(params: dict, **kwargs) -> None:
    for key, value in kwargs.items():
        if value is not None:
            params[key] = value


def register(mcp, deps: Deps) -> None:
    @mcp.tool()
    async def clipici_list_clips(job_id: str, *, ctx: Context) -> dict:
        """List all clips produced by a job, with title, hook_text, timing,
        virality_score, aspect_ratio, status, and output/thumbnail URLs.
        Returns {clips: [...], count: N}."""
        api_key = deps.resolve_api_key(ctx)
        clips = await deps.client.request_json(
            "GET", f"/api/jobs/{job_id}/clips", api_key=api_key
        )
        clips = clips or []
        return {"clips": clips, "count": len(clips)}

    @mcp.tool()
    async def clipici_get_clip(clip_id: str, *, ctx: Context) -> dict:
        """Get one clip's full detail (incl. subtitle_text, social_copy, speakers)."""
        api_key = deps.resolve_api_key(ctx)
        return await deps.client.request_json("GET", f"/api/clips/{clip_id}", api_key=api_key)

    @mcp.tool()
    async def clipici_download_clip(
        clip_id: str,
        dest_path: str | None = None,
        platform: str | None = None,
        brand_id: str | None = None,
        position: str | None = None,
        size: str | None = None,
        *,
        ctx: Context,
    ) -> dict:
        """Download a finished clip. With dest_path (stdio only) the MP4 is streamed
        to that local file/folder → {saved_path, bytes}. Without it, returns a
        presigned {download_url} (expires in ~1h). Optional watermark controls:
        platform (tiktok|reels|shorts|universal), brand_id ("off" or a brand UUID),
        position, size."""
        api_key = deps.resolve_api_key(ctx)
        params: dict = {}
        _opt(params, platform=platform, brand_id=brand_id, position=position, size=size)
        if dest_path:
            deps.require_stdio("Salvarea clipului pe disc (dest_path)")
            dest = Path(dest_path).expanduser()
            if dest.is_dir():
                dest = dest / f"clip-{clip_id}.mp4"
            written = await deps.client.download_to_file(
                f"/api/clips/{clip_id}/download/file", dest, api_key=api_key, params=params
            )
            return {"saved_path": str(dest), "bytes": written}
        return await deps.client.request_json(
            "GET", f"/api/clips/{clip_id}/download", api_key=api_key, params=params
        )

    @mcp.tool()
    async def clipici_download_job_output(
        job_id: str, dest_path: str | None = None, *, ctx: Context
    ) -> dict:
        """Download a caption-only job's single output video. With dest_path (stdio)
        streams the MP4 to disk → {saved_path, bytes}; otherwise call clipici_get_job
        and use its output_url. Only valid for caption_only jobs."""
        api_key = deps.resolve_api_key(ctx)
        if not dest_path:
            job = await deps.client.request_json(
                "GET", f"/api/jobs/{job_id}", api_key=api_key
            )
            url = job.get("output_url")
            if not url:
                raise ClipiciError("Jobul nu are încă un fișier de ieșire (sau nu e caption-only).")
            return {"output_url": url}
        deps.require_stdio("Salvarea fișierului pe disc (dest_path)")
        dest = Path(dest_path).expanduser()
        if dest.is_dir():
            dest = dest / f"clipici-{job_id}.mp4"
        written = await deps.client.download_to_file(
            f"/api/jobs/{job_id}/output/file", dest, api_key=api_key
        )
        return {"saved_path": str(dest), "bytes": written}

    @mcp.tool()
    async def clipici_get_captions(clip_id: str, format: str = "srt", *, ctx: Context) -> dict:
        """Get a clip's captions as subtitle text. format = 'srt' or 'vtt'.
        Returns {format, content}."""
        api_key = deps.resolve_api_key(ctx)
        fmt = (format or "srt").lower()
        if fmt not in ("srt", "vtt"):
            raise ClipiciError("format trebuie să fie 'srt' sau 'vtt'.")
        text = await deps.client.request_text(
            "GET", f"/api/clips/{clip_id}/subtitles.{fmt}", api_key=api_key
        )
        return {"format": fmt, "content": text}
