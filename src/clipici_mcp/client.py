"""Async HTTP client wrapping the Clipici REST API.

A thin layer over httpx: per-request Bearer auth (so the same pooled client can
serve different callers' keys in remote/multi-tenant mode), Romanian error
normalization, and 429 backoff honoring Retry-After. No `mcp` dependency.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx

from .errors import ClipiciError, format_api_error

# /upload/complete pulls the file from R2 and ffprobes it; prod gunicorn timeout
# is 180s, so give the API call headroom beyond that.
DEFAULT_TIMEOUT = 30.0
COMPLETE_TIMEOUT = 200.0
UPLOAD_TIMEOUT = 600.0
_UPLOAD_CHUNK = 1024 * 1024


def _parse_retry_after(value: str | None, default: float = 60.0) -> float:
    if not value:
        return default
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return default


class ClipiciClient:
    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.base_url = base_url
        self._max_retries = max_retries
        self._client = httpx.AsyncClient(
            base_url=base_url, timeout=timeout, transport=transport, follow_redirects=True
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    @staticmethod
    def _auth_headers(api_key: str | None) -> dict[str, str]:
        if not api_key:
            raise ClipiciError(
                "Lipsește cheia API. Setează CLIPICI_API_KEY (clpc_live_…).", status=401
            )
        return {"Authorization": f"Bearer {api_key}"}

    @staticmethod
    def _safe_json(resp: httpx.Response) -> Any:
        try:
            return resp.json()
        except Exception:
            return {}

    async def _send(
        self,
        method: str,
        path: str,
        *,
        api_key: str | None,
        json: Any = None,
        params: dict | None = None,
        timeout: float | None = None,
    ) -> httpx.Response:
        headers = self._auth_headers(api_key)
        last: httpx.Response | None = None
        for attempt in range(self._max_retries + 1):
            try:
                resp = await self._client.request(
                    method, path, headers=headers, json=json, params=params, timeout=timeout
                )
            except httpx.TimeoutException:
                raise ClipiciError(
                    "Serverul Clipici nu a răspuns la timp. Reîncearcă.", status=None
                )
            except httpx.HTTPError as exc:
                raise ClipiciError(f"Eroare de rețea către Clipici: {exc}", status=None)
            last = resp
            if resp.status_code == 429 and attempt < self._max_retries:
                await asyncio.sleep(_parse_retry_after(resp.headers.get("Retry-After")))
                continue
            return resp
        return last  # type: ignore[return-value]

    async def request_json(
        self,
        method: str,
        path: str,
        *,
        api_key: str | None,
        json: Any = None,
        params: dict | None = None,
        timeout: float | None = None,
    ) -> Any:
        resp = await self._send(
            method, path, api_key=api_key, json=json, params=params, timeout=timeout
        )
        if resp.status_code >= 400:
            raise ClipiciError(
                format_api_error(self._safe_json(resp), resp.status_code), resp.status_code
            )
        if resp.status_code == 204 or not resp.content:
            return None
        return self._safe_json(resp)

    async def request_text(
        self,
        method: str,
        path: str,
        *,
        api_key: str | None,
        params: dict | None = None,
    ) -> str:
        """For endpoints returning text/plain (e.g. .srt / .vtt subtitles)."""
        resp = await self._send(method, path, api_key=api_key, params=params)
        if resp.status_code >= 400:
            raise ClipiciError(
                format_api_error(self._safe_json(resp), resp.status_code), resp.status_code
            )
        return resp.text

    async def put_file(
        self, upload_url: str, file_path: Path, content_type: str, *, api_key: str | None = None
    ) -> None:
        """PUT a local file to a presigned (R2) or local-dev upload URL.

        Sends Content-Length (S3/R2 presigned PUT requires it) by reading the
        bytes; only the local-dev sink needs the bearer header (api_key set)."""
        data = file_path.read_bytes()
        headers = {"Content-Type": content_type, "Content-Length": str(len(data))}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        resp = await self._client.put(
            upload_url, content=data, headers=headers, timeout=UPLOAD_TIMEOUT
        )
        if resp.status_code >= 400:
            raise ClipiciError(
                f"Încărcarea fișierului a eșuat ({resp.status_code}).", resp.status_code
            )

    async def put_bytes(
        self, upload_url: str, data: bytes, content_type: str, *, api_key: str | None = None
    ) -> None:
        headers = {"Content-Type": content_type, "Content-Length": str(len(data))}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        resp = await self._client.put(
            upload_url, content=data, headers=headers, timeout=UPLOAD_TIMEOUT
        )
        if resp.status_code >= 400:
            raise ClipiciError(
                f"Încărcarea fișierului a eșuat ({resp.status_code}).", resp.status_code
            )

    async def download_to_file(
        self, path: str, dest: Path, *, api_key: str | None, params: dict | None = None
    ) -> int:
        """Stream an API endpoint's bytes to a local file. Returns bytes written."""
        headers = self._auth_headers(api_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        written = 0
        async with self._client.stream(
            "GET", path, headers=headers, params=params, timeout=UPLOAD_TIMEOUT
        ) as resp:
            if resp.status_code >= 400:
                body = await resp.aread()
                try:
                    import json as _json

                    detail = format_api_error(_json.loads(body), resp.status_code)
                except Exception:
                    detail = format_api_error({}, resp.status_code)
                raise ClipiciError(detail, resp.status_code)
            with open(dest, "wb") as f:
                async for chunk in resp.aiter_bytes(_UPLOAD_CHUNK):
                    f.write(chunk)
                    written += len(chunk)
        return written

    async def fetch_url_to_file(self, url: str, dest: Path) -> tuple[str, int]:
        """Download an arbitrary public URL to a local file (for url= ingest).

        Returns (content_type, bytes_written)."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        written = 0
        content_type = "application/octet-stream"
        async with httpx.AsyncClient(follow_redirects=True, timeout=UPLOAD_TIMEOUT) as c:
            async with c.stream("GET", url) as resp:
                if resp.status_code >= 400:
                    raise ClipiciError(
                        f"Nu am putut descărca URL-ul ({resp.status_code}).", resp.status_code
                    )
                content_type = resp.headers.get("Content-Type", content_type).split(";")[0]
                with open(dest, "wb") as f:
                    async for chunk in resp.aiter_bytes(_UPLOAD_CHUNK):
                        f.write(chunk)
                        written += len(chunk)
        return content_type, written
