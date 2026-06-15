"""Clip editing tools — regenerate, subtitle edits, diacritics, trim/split/merge,
multi-aspect export."""
from __future__ import annotations

from mcp.server.fastmcp import Context

from ..deps import Deps
from ..errors import ClipiciError


def _opt(body: dict, **kwargs) -> None:
    for key, value in kwargs.items():
        if value is not None:
            body[key] = value


def register(mcp, deps: Deps) -> None:
    @mcp.tool()
    async def clipici_regenerate_clip(
        clip_id: str,
        aspect_ratio: str | None = None,
        caption_style: str | None = None,
        caption_size: str | None = None,
        caption_position: str | None = None,
        hook_overlay: bool | None = None,
        hook_style: str | None = None,
        template_type: str | None = None,
        caption_emojis: bool | None = None,
        watermark_override: str | None = None,
        *,
        ctx: Context,
    ) -> dict:
        """Re-render a clip with new settings (only the fields you pass change):
        aspect_ratio (9:16|1:1|16:9), caption_style/size/position, hook_overlay,
        hook_style, template_type (standard|split_screen|active_speaker|pip),
        caption_emojis, watermark_override ("off"|"@handle"|brand UUID). Returns
        {status:"regenerating", clip_id}; poll clipici_get_clip for completion."""
        api_key = deps.resolve_api_key(ctx)
        body: dict = {}
        _opt(
            body,
            aspect_ratio=aspect_ratio,
            caption_style=caption_style,
            caption_size=caption_size,
            caption_position=caption_position,
            hook_overlay=hook_overlay,
            hook_style=hook_style,
            template_type=template_type,
            caption_emojis=caption_emojis,
            watermark_override=watermark_override,
        )
        return await deps.client.request_json(
            "POST", f"/api/clips/{clip_id}/regenerate", api_key=api_key, json=body
        )

    @mcp.tool()
    async def clipici_edit_subtitles(clip_id: str, subtitles: list, *, ctx: Context) -> dict:
        """Replace a clip's caption phrases. subtitles is a list of
        {start, end, text, confidence?} (seconds). Marks the clip's captions as
        user-edited so later regenerations keep your text verbatim."""
        api_key = deps.resolve_api_key(ctx)
        if not isinstance(subtitles, list) or not subtitles:
            raise ClipiciError("subtitles trebuie să fie o listă ne-goală de {start, end, text}.")
        return await deps.client.request_json(
            "PUT", f"/api/clips/{clip_id}/subtitles", api_key=api_key, json={"subtitles": subtitles}
        )

    @mcp.tool()
    async def clipici_restore_diacritics(clip_id: str, apply: bool = False, *, ctx: Context) -> dict:
        """Propose correct Romanian diacritics (ă â î ș ț) for a clip's current
        captions. Returns {engine, changed_indices, subtitles}. With apply=true the
        corrected captions are also saved (and the clip marked edited)."""
        api_key = deps.resolve_api_key(ctx)
        clip = await deps.client.request_json("GET", f"/api/clips/{clip_id}", api_key=api_key)
        subs = (clip or {}).get("subtitle_text") or []
        if not subs:
            raise ClipiciError("Clipul nu are subtitrări de corectat.")
        proposal = await deps.client.request_json(
            "POST",
            f"/api/clips/{clip_id}/subtitles/restore-diacritics",
            api_key=api_key,
            json={"subtitles": subs},
        )
        if apply and (proposal or {}).get("subtitles"):
            await deps.client.request_json(
                "PUT",
                f"/api/clips/{clip_id}/subtitles",
                api_key=api_key,
                json={"subtitles": proposal["subtitles"]},
            )
            proposal["applied"] = True
        return proposal

    @mcp.tool()
    async def clipici_trim_clip(
        clip_id: str, start_time: float, end_time: float, *, ctx: Context
    ) -> dict:
        """Trim a clip to a new [start_time, end_time] window (seconds). Fast when
        the new range is within the existing clip; otherwise re-renders."""
        api_key = deps.resolve_api_key(ctx)
        return await deps.client.request_json(
            "POST",
            f"/api/clips/{clip_id}/trim",
            api_key=api_key,
            json={"start_time": start_time, "end_time": end_time},
        )

    @mcp.tool()
    async def clipici_split_clip(clip_id: str, split_at: float, *, ctx: Context) -> dict:
        """Split a clip into two at split_at (seconds relative to the clip start).
        Returns {status:"splitting", clip_a_id, clip_b_id}."""
        api_key = deps.resolve_api_key(ctx)
        return await deps.client.request_json(
            "POST", f"/api/clips/{clip_id}/split", api_key=api_key, json={"split_at": split_at}
        )

    @mcp.tool()
    async def clipici_merge_clips(job_id: str, clip_ids: list, *, ctx: Context) -> dict:
        """Merge 2–5 clips from the same job into one montage clip (in the given
        order). Returns {status:"merging", clip_id}."""
        api_key = deps.resolve_api_key(ctx)
        if not isinstance(clip_ids, list) or not (2 <= len(clip_ids) <= 5):
            raise ClipiciError("clip_ids trebuie să conțină între 2 și 5 id-uri.")
        return await deps.client.request_json(
            "POST", f"/api/jobs/{job_id}/clips/merge", api_key=api_key, json={"clip_ids": clip_ids}
        )

    @mcp.tool()
    async def clipici_export_aspect_ratios(
        clip_id: str, aspect_ratios: list | None = None, *, ctx: Context
    ) -> dict:
        """Clone a clip into multiple aspect ratios in one go. aspect_ratios is a
        subset of ["9:16","1:1","16:9"] (default: all three). Returns the new
        variant clip ids."""
        api_key = deps.resolve_api_key(ctx)
        ratios = aspect_ratios or ["9:16", "1:1", "16:9"]
        return await deps.client.request_json(
            "POST",
            f"/api/clips/{clip_id}/export-all",
            api_key=api_key,
            json={"aspect_ratios": ratios},
        )
