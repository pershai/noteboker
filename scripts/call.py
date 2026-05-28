"""Tiny CLI for calling noteboker MCP tools from the shell.

Usage:
    python scripts/call.py <tool_name> [json_args]

Examples:
    python scripts/call.py archive_health
    python scripts/call.py archive_list_sections
    python scripts/call.py archive_recent '{"limit": 3}'
    python scripts/call.py archive_search '{"query": "portrait lens", "section": "lenses"}'
    python scripts/call.py archive_get '{"id": "<uuid>"}'

The URL is taken from MCP_URL env var (default: http://localhost:8765/mcp).
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def call(tool: str, args: dict) -> None:
    url = os.environ.get("MCP_URL", "http://localhost:8765/mcp")

    async with streamablehttp_client(url) as (r, w, _):
        async with ClientSession(r, w) as session:
            await session.initialize()

            if tool == "list_tools":
                tools = await session.list_tools()
                print(json.dumps([t.name for t in tools.tools], indent=2))
                return

            result = await session.call_tool(tool, args)
            for block in result.content:
                text = getattr(block, "text", None)
                if text is None:
                    print(repr(block))
                    continue
                try:
                    print(json.dumps(json.loads(text), indent=2, ensure_ascii=False))
                except (json.JSONDecodeError, TypeError):
                    print(text)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2

    tool = sys.argv[1]
    args_json = sys.argv[2] if len(sys.argv) > 2 else "{}"
    try:
        args = json.loads(args_json)
    except json.JSONDecodeError as e:
        print(f"Invalid JSON arguments: {e}", file=sys.stderr)
        return 2

    asyncio.run(call(tool, args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
