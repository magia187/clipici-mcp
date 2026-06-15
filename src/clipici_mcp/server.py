"""FastMCP server entrypoint. Registers all tools/resources/prompts and runs
either over stdio (local, default) or Streamable-HTTP (remote/hosted)."""
from __future__ import annotations

import logging

from mcp.server.fastmcp import FastMCP

from .client import ClipiciClient
from .config import Config, load_config
from .deps import Deps
from .tools import account, clips as clips_tools, create, editing, jobs as jobs_tools
from . import prompts, resources

logger = logging.getLogger("clipici_mcp")

INSTRUCTIONS = (
    "Clipici turns long videos into captioned, viral-ready short clips with "
    "correct Romanian diacritics. Typical flow: clipici_create_clips (upload a "
    "local file or a URL) → clipici_wait_for_job → clipici_list_clips → "
    "clipici_download_clip. Use clipici_caption_video to only burn captions onto a "
    "video you already cut. clipici_whoami/clipici_usage report account and quota."
)


def build_server() -> tuple[FastMCP, Config]:
    config = load_config()
    client = ClipiciClient(config.api_url)
    deps = Deps(config=config, client=client)

    mcp = FastMCP(
        "Clipici",
        instructions=INSTRUCTIONS,
        host=config.http_host,
        port=config.http_port,
        # Plain-JSON, stateless HTTP responses instead of long-lived SSE streams.
        # Required to work behind Cloudflare (proxied) + Caddy: a CDN buffers the
        # SSE response so the client never receives the handshake reply and hangs.
        # No effect on the stdio transport (local uvx use).
        json_response=True,
        stateless_http=True,
    )

    account.register(mcp, deps)
    create.register(mcp, deps)
    jobs_tools.register(mcp, deps)
    clips_tools.register(mcp, deps)
    editing.register(mcp, deps)
    resources.register(mcp, deps)
    prompts.register(mcp, deps)

    return mcp, config


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    mcp, config = build_server()
    logger.info(
        "Starting Clipici MCP — transport=%s api_url=%s", config.transport, config.api_url
    )
    if config.is_http:
        mcp.run(transport="streamable-http")
    else:
        mcp.run()


if __name__ == "__main__":
    main()
