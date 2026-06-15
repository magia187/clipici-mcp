"""Upload & job-creation tools — the presign → PUT → complete flow, plus the
caption-only (bring-your-own-video) variant."""
from __future__ import annotations

import mimetypes
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlparse

from mcp.server.fastmcp import Context

from ..client import COMPLETE_TIMEOUT
from ..deps import Deps
from ..errors import ClipiciError

_VIDEO_EXTS = ("mp4", "m4v", "mov", "webm", "mkv")


def _opt(body: dict, **kwargs) -> None:
    """Add only the keys whose value isn't None (let the server apply defaults)."""
    for key, value in kwargs.items():
        if value is not None:
            body[key] = value


def _filename_from_url(url: str) -> str:
    path = urlparse(url).path or ""
    name = unquote(path.rsplit("/", 1)[-1]) if path else ""
    if not name or "." not in name:
        return "video.mp4"
    if name.rsplit(".", 1)[-1].lower() not in _VIDEO_EXTS:
        return "video.mp4"
    return name


async def _materialize(deps: Deps, file_path, url, tmpdir: Path, label: str) -> tuple[Path, str]:
    """Resolve a video source to a local file on disk (so we can PUT its bytes).

    file_path → stdio only. url → downloaded into tmpdir (works in any mode)."""
    if file_path and url:
        raise ClipiciError("Oferă DOAR file_path SAU url, nu ambele.")
    if file_path:
        deps.require_stdio(f"Încărcarea unui fișier local ({label})")
        p = Path(file_path).expanduser()
        if not p.is_file():
            raise ClipiciError(f"Fișierul nu există: {p}")
        return p, p.name
    if url:
        name = _filename_from_url(url)
        dest = tmpdir / name
        await deps.client.fetch_url_to_file(url, dest)
        return dest, name
    raise ClipiciError("Trebuie să oferi file_path (un fișier local) sau url (un link public).")


async def _presign_and_put(deps: Deps, api_key: str, path: Path) -> str:
    """Standard upload: presign → PUT the bytes → return the r2_key."""
    content_type = mimetypes.guess_type(path.name)[0] or "video/mp4"
    presign = await deps.client.request_json(
        "POST",
        "/api/upload/presign",
        api_key=api_key,
        json={
            "filename": path.name,
            "content_type": content_type,
            "size_bytes": path.stat().st_size,
        },
    )
    await deps.client.put_file(
        presign["upload_url"],
        path,
        presign["content_type"],
        api_key=api_key if presign.get("mode") == "local" else None,
    )
    return presign["r2_key"]


def register(mcp, deps: Deps) -> None:
    @mcp.tool()
    async def clipici_create_clips(
        file_path: str | None = None,
        url: str | None = None,
        content_type_hint: str | None = None,
        trim_start: float | None = None,
        trim_end: float | None = None,
        caption_style: str | None = None,
        caption_size: str | None = None,
        caption_position: str | None = None,
        progress_bar: bool | None = None,
        progress_bar_style: str | None = None,
        *,
        ctx: Context,
    ) -> dict:
        """Upload a video to Clipici and start the AI clip-generation pipeline
        (transcribe → select best moments → cut → burn Romanian captions).

        Provide EITHER file_path (a local video — works only when this server runs
        locally over stdio) OR url (a publicly downloadable video URL; note YouTube
        page links won't work here). Optional: content_type_hint (tv|podcast|vlog|
        news), trim_start/trim_end (seconds, process only a window), and a caption
        preset (caption_style/size/position, progress_bar, progress_bar_style).

        Returns {job_id, status, queue_position}. Then call clipici_wait_for_job,
        then clipici_list_clips, then clipici_download_clip."""
        api_key = deps.resolve_api_key(ctx)
        with tempfile.TemporaryDirectory() as tmp:
            path, name = await _materialize(deps, file_path, url, Path(tmp), "video")
            r2_key = await _presign_and_put(deps, api_key, path)
        body = {"r2_key": r2_key, "original_filename": name}
        _opt(
            body,
            content_type_hint=content_type_hint,
            trim_start=trim_start,
            trim_end=trim_end,
            caption_style=caption_style,
            caption_size=caption_size,
            caption_position=caption_position,
            progress_bar=progress_bar,
            progress_bar_style=progress_bar_style,
        )
        return await deps.client.request_json(
            "POST", "/api/upload/complete", api_key=api_key, json=body, timeout=COMPLETE_TIMEOUT
        )

    @mcp.tool()
    async def clipici_caption_video(
        file_path: str | None = None,
        url: str | None = None,
        audio_file_path: str | None = None,
        caption_style: str = "trendy",
        caption_size: str = "medium",
        caption_position: str = "bottom_safe",
        progress_bar: bool = False,
        progress_bar_style: str = "bar",
        trim_start: float | None = None,
        trim_end: float | None = None,
        *,
        ctx: Context,
    ) -> dict:
        """Caption-only (bring-your-own-video): burn Romanian captions onto a video
        you already cut, without re-clipping it. Output is a single finished file on
        the job (no separate clips). Provide file_path (stdio) or url for the video;
        audio_file_path (stdio only) optionally supplies a separate audio track to
        transcribe. Returns {job_id, status, queue_position}; retrieve the result
        with clipici_get_job then clipici_download_job_output."""
        api_key = deps.resolve_api_key(ctx)
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            video_path, video_name = await _materialize(deps, file_path, url, tmpdir, "video")

            audio_path = None
            if audio_file_path:
                deps.require_stdio("Adăugarea unei piste audio locale (audio_file_path)")
                audio_path = Path(audio_file_path).expanduser()
                if not audio_path.is_file():
                    raise ClipiciError(f"Fișierul audio nu există: {audio_path}")

            presign_req = {
                "video_filename": video_name,
                "video_content_type": mimetypes.guess_type(video_name)[0] or "video/mp4",
                "video_size_bytes": video_path.stat().st_size,
            }
            if audio_path is not None:
                presign_req["audio"] = {
                    "filename": audio_path.name,
                    "content_type": mimetypes.guess_type(audio_path.name)[0] or "audio/mpeg",
                    "size_bytes": audio_path.stat().st_size,
                }

            presign = await deps.client.request_json(
                "POST", "/api/upload/caption-only/presign", api_key=api_key, json=presign_req
            )
            v = presign["video"]
            await deps.client.put_file(
                v["upload_url"],
                video_path,
                v["content_type"],
                api_key=api_key if v.get("mode") == "local" else None,
            )
            audio_r2_key = None
            if audio_path is not None and presign.get("audio"):
                a = presign["audio"]
                await deps.client.put_file(
                    a["upload_url"],
                    audio_path,
                    a["content_type"],
                    api_key=api_key if a.get("mode") == "local" else None,
                )
                audio_r2_key = a["r2_key"]

        body = {
            "video_r2_key": v["r2_key"],
            "original_filename": video_name,
            "caption_style": caption_style,
            "caption_size": caption_size,
            "caption_position": caption_position,
            "progress_bar": progress_bar,
            "progress_bar_style": progress_bar_style,
        }
        _opt(body, audio_r2_key=audio_r2_key, trim_start=trim_start, trim_end=trim_end)
        return await deps.client.request_json(
            "POST",
            "/api/upload/caption-only/complete",
            api_key=api_key,
            json=body,
            timeout=COMPLETE_TIMEOUT,
        )
