"""Genuine Official Python MCP SDK stdio client for employee-scoped tool calls.

Each call sequence connects to ``python -m app.mcp_server.server`` over real
JSON-RPC stdio transport, injects the server-verified ``MCP_AUTH_EMPLOYEE_ID``
into the isolated subprocess environment, runs handshake + tool discovery
(``list_tools``), and invokes the requested tool via ``call_tool``.
"""

import json
import logging
import os
import sys
import time
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

logger = logging.getLogger(__name__)


async def call_mcp_stdio_tool(
    authenticated_employee_id: str,
    tool_name: str,
    arguments: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Invoke a tool on ``app.mcp_server.server`` through the real MCP stdio protocol."""
    auth_id = (authenticated_employee_id or "").strip().upper()
    if not auth_id:
        return {"status": "access_denied", "message": "Authentication required."}

    env = dict(os.environ)
    env["MCP_AUTH_EMPLOYEE_ID"] = auth_id

    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp_server.server"],
        env=env,
    )

    t0 = time.perf_counter()
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            discovered = await session.list_tools()
            available_names = {tool.name for tool in discovered.tools}
            if tool_name not in available_names:
                return {
                    "status": "error",
                    "message": f"MCP tool '{tool_name}' is not registered on the server.",
                }

            result = await session.call_tool(tool_name, arguments or {})
            elapsed_ms = (time.perf_counter() - t0) * 1000
            logger.info(
                "MCP stdio call completed tool=%s employee=%s elapsed_ms=%.1f is_error=%s",
                tool_name,
                auth_id,
                elapsed_ms,
                bool(result.isError),
            )

            if result.isError:
                return {
                    "status": "error",
                    "message": "The MCP tool reported an execution error.",
                }

            for block in result.content:
                text = getattr(block, "text", None)
                if not text:
                    continue
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        return parsed
                    return {"status": "ok", "data": parsed}
                except json.JSONDecodeError:
                    return {"status": "ok", "message": text}

            return {"status": "error", "message": "MCP tool returned empty content."}
