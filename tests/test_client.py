import httpx
import pytest

from clipici_mcp.client import ClipiciClient
from clipici_mcp.errors import ClipiciError


async def test_request_json_success_sends_bearer():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={"ok": True})

    c = ClipiciClient("http://test", transport=httpx.MockTransport(handler))
    res = await c.request_json("GET", "/x", api_key="clpc_live_k")
    assert res == {"ok": True}
    assert seen["auth"] == "Bearer clpc_live_k"
    await c.aclose()


async def test_429_backoff_then_success_honors_retry_after():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, json={"detail": "slow"})
        return httpx.Response(200, json={"ok": True})

    c = ClipiciClient("http://test", transport=httpx.MockTransport(handler))
    res = await c.request_json("GET", "/x", api_key="k")
    assert res == {"ok": True}
    assert calls["n"] == 2  # retried exactly once
    await c.aclose()


async def test_429_exhausts_and_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "0"}, json={"detail": "slow"})

    c = ClipiciClient("http://test", max_retries=1, transport=httpx.MockTransport(handler))
    with pytest.raises(ClipiciError) as exc:
        await c.request_json("GET", "/x", api_key="k")
    assert exc.value.status == 429
    await c.aclose()


async def test_error_body_normalized():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(402, json={"detail": "Ai depășit limita lunară."})

    c = ClipiciClient("http://test", transport=httpx.MockTransport(handler))
    with pytest.raises(ClipiciError) as exc:
        await c.request_json("GET", "/x", api_key="k")
    assert "limita" in str(exc.value)
    assert exc.value.status == 402
    await c.aclose()


async def test_missing_api_key_raises_401():
    c = ClipiciClient(
        "http://test", transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))
    )
    with pytest.raises(ClipiciError) as exc:
        await c.request_json("GET", "/x", api_key=None)
    assert exc.value.status == 401
    await c.aclose()


async def test_request_text_returns_body():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="1\n00:00:00,000 --> 00:00:01,000\nSalut\n")

    c = ClipiciClient("http://test", transport=httpx.MockTransport(handler))
    text = await c.request_text("GET", "/clips/1/subtitles.srt", api_key="k")
    assert "Salut" in text
    await c.aclose()
