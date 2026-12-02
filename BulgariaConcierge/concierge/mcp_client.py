"""MCP client: connects the Open-Meteo weather server and the Airbnb server, exposes them as LangChain tools."""
from __future__ import annotations

import logging
import os
import shutil
import sys

from langchain_mcp_adapters.client import MultiServerMCPClient

from concierge.config import AIRBNB_ENABLED, AIRBNB_IGNORE_ROBOTS, PROJECT_ROOT

log = logging.getLogger("concierge.mcp")


def server_config() -> dict:
    env = dict(os.environ)  # pass proxy / CA settings through to the child processes
    servers: dict = {}
    weather_url = os.getenv("WEATHER_MCP_URL")  # e.g. http://localhost:8765/mcp if you run it separately
    if weather_url:
        servers["weather"] = {"transport": "streamable_http", "url": weather_url}
    else:
        servers["weather"] = {
            "transport": "stdio",
            "command": sys.executable,
            "args": [str(PROJECT_ROOT / "mcp_servers" / "weather_server.py")],
            "env": env,
        }
    if AIRBNB_ENABLED and shutil.which("npx"):
        args = ["-y", "@openbnb/mcp-server-airbnb"]
        if AIRBNB_IGNORE_ROBOTS:
            args.append("--ignore-robots-txt")
        # Node's fetch ignores HTTPS_PROXY unless NODE_USE_ENV_PROXY is set (Node >= 22.21).
        servers["airbnb"] = {"transport": "stdio", "command": "npx", "args": args,
                             "env": {**env, "NODE_USE_ENV_PROXY": env.get("NODE_USE_ENV_PROXY", "1")}}
    elif AIRBNB_ENABLED:
        log.warning("npx not found - Airbnb MCP server disabled")
    return servers


async def load_mcp_tools() -> dict[str, list]:
    """Return {"weather": [...tools], "airbnb": [...tools]}; a server that fails to start yields []."""
    out: dict[str, list] = {}
    for name, cfg in server_config().items():
        try:
            client = MultiServerMCPClient({name: cfg})
            out[name] = await client.get_tools()
            log.info("MCP server %s: %s", name, [t.name for t in out[name]])
        except Exception as exc:  # noqa: BLE001
            log.error("MCP server %s failed to start: %s", name, exc)
            out[name] = []
    return out
