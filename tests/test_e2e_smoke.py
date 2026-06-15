"""Opt-in end-to-end smoke test against a REAL local backend.

Skipped unless CLIPICI_E2E=1. Exercises the full upload contract the MCP tools
rely on (presign → PUT → complete → poll → download), using ClipiciClient
directly so it runs without the `mcp` SDK installed.

    CLIPICI_E2E=1 \
    CLIPICI_API_URL=http://localhost:8000 \
    CLIPICI_API_KEY=clpc_live_… \
    CLIPICI_E2E_VIDEO=./sample.mp4 \
    pytest -q tests/test_e2e_smoke.py
"""
import asyncio
import mimetypes
import os
from pathlib import Path

import pytest

from clipici_mcp.client import ClipiciClient

pytestmark = pytest.mark.skipif(
    os.environ.get("CLIPICI_E2E") != "1", reason="set CLIPICI_E2E=1 to run the live smoke test"
)


async def _run() -> None:
    api_url = os.environ.get("CLIPICI_API_URL", "http://localhost:8000")
    api_key = os.environ["CLIPICI_API_KEY"]
    video = Path(os.environ["CLIPICI_E2E_VIDEO"]).expanduser()
    assert video.is_file(), f"sample video not found: {video}"

    c = ClipiciClient(api_url)
    try:
        me = await c.request_json("GET", "/api/auth/me", api_key=api_key)
        print("authenticated as", me.get("email"))

        ct = mimetypes.guess_type(video.name)[0] or "video/mp4"
        presign = await c.request_json(
            "POST",
            "/api/upload/presign",
            api_key=api_key,
            json={"filename": video.name, "content_type": ct, "size_bytes": video.stat().st_size},
        )
        await c.put_file(
            presign["upload_url"],
            video,
            presign["content_type"],
            api_key=api_key if presign.get("mode") == "local" else None,
        )
        job = await c.request_json(
            "POST",
            "/api/upload/complete",
            api_key=api_key,
            json={"r2_key": presign["r2_key"], "original_filename": video.name},
            timeout=200.0,
        )
        job_id = job["job_id"]
        print("job", job_id, "queued")

        # Poll to completion (cap ~15 min).
        waited = 0
        status = job.get("status")
        while waited < 900:
            prog = await c.request_json("GET", f"/api/jobs/{job_id}/progress", api_key=api_key)
            status = prog.get("status")
            print("status", status, prog.get("progress"))
            if status in ("done", "failed"):
                break
            await asyncio.sleep(5)
            waited += 5
        assert status == "done", f"job ended as {status}"

        clips = await c.request_json("GET", f"/api/jobs/{job_id}/clips", api_key=api_key)
        assert clips, "no clips produced"
        clip_id = clips[0]["id"]

        dest = Path("/tmp") / f"clipici-e2e-{clip_id}.mp4"
        n = await c.download_to_file(
            f"/api/clips/{clip_id}/download/file", dest, api_key=api_key
        )
        assert n > 0 and dest.stat().st_size > 0
        print("downloaded", n, "bytes →", dest)
    finally:
        await c.aclose()


def test_e2e_smoke():
    asyncio.run(_run())
