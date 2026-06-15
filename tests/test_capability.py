import httpx
import pytest

from clipici_mcp.client import ClipiciClient
from clipici_mcp.config import Config
from clipici_mcp.deps import Deps
from clipici_mcp.errors import ClipiciError


def _deps(transport: str, api_key: str | None = "clpc_live_env") -> Deps:
    cfg = Config(
        api_url="http://t",
        api_key=api_key,
        transport=transport,
        http_host="0.0.0.0",
        http_port=9000,
    )
    client = ClipiciClient("http://t", transport=httpx.MockTransport(lambda r: httpx.Response(200)))
    return Deps(config=cfg, client=client)


async def test_require_stdio_blocks_in_http():
    d = _deps("http")
    with pytest.raises(ClipiciError) as exc:
        d.require_stdio("Încărcarea unui fișier local")
    assert "stdio" in str(exc.value).lower()
    await d.client.aclose()


async def test_require_stdio_ok_in_stdio():
    d = _deps("stdio")
    d.require_stdio("orice")  # must not raise
    await d.client.aclose()


async def test_resolve_uses_env_key_in_stdio():
    d = _deps("stdio", api_key="clpc_live_env")
    assert d.resolve_api_key(None) == "clpc_live_env"
    await d.client.aclose()


async def test_resolve_prefers_request_header_in_http():
    d = _deps("http", api_key="clpc_live_env")

    class _Req:
        headers = {"authorization": "Bearer clpc_live_header"}

    class _RC:
        request = _Req()

    class _Ctx:
        request_context = _RC()

    assert d.resolve_api_key(_Ctx()) == "clpc_live_header"
    await d.client.aclose()


async def test_resolve_raises_when_no_key():
    d = _deps("stdio", api_key=None)
    with pytest.raises(ClipiciError) as exc:
        d.resolve_api_key(None)
    assert exc.value.status == 401
    await d.client.aclose()
