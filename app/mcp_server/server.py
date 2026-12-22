"""Genuine Model Context Protocol (MCP) server built with Official Python MCP SDK.

Uses ``mcp.server.fastmcp.FastMCP`` (official ``mcp>=1.24,<2`` package) so the
server exposes typed tools over stdio transport, compatible with Google ADK's
MCPToolset and any standard MCP client.

Security boundary:
- ``MCP_AUTH_EMPLOYEE_ID`` is injected strictly by the trusted host process
  after verifying the user's HttpOnly session cookie.
- Tools enforce ``enforce_employee_scope()`` so callers can never read or write
  another employee's private records.
"""

import os
from typing import Any

from mcp.server.fastmcp import FastMCP

from app.database.connection import PostgresRepository
from app.mcp_server.tools import (
    AuthorizationError,
    create_ticket_tool,
    get_employee_devices_tool,
    get_leave_balance_tool,
    get_ticket_by_id_tool,
    list_tickets_tool,
)

mcp = FastMCP(
    name="helpdesk-ai-mcp",
    instructions=(
        "Employee-scoped HR & IT HelpDesk tools backed by PostgreSQL. "
        "All private operations are restricted to the server-authenticated employee."
    ),
)

_repo = PostgresRepository()


def _get_authenticated_employee_id() -> str:
    """Resolve authenticated employee ID from trusted server environment."""
    emp_id = os.environ.get("MCP_AUTH_EMPLOYEE_ID", "").strip().upper()
    if not emp_id:
        raise AuthorizationError(
            "MCP server is missing trusted authenticated employee context."
        )
    return emp_id


@mcp.tool()
def get_leave_balance(requested_employee_id: str | None = None) -> dict[str, Any]:
    """Get the authenticated employee's remaining annual, sick, and floating leave."""
    try:
        auth_id = _get_authenticated_employee_id()
        return get_leave_balance_tool(_repo, auth_id, requested_employee_id)
    except AuthorizationError as exc:
        return {"status": "access_denied", "message": str(exc)}


@mcp.tool()
def get_assigned_devices(requested_employee_id: str | None = None) -> dict[str, Any]:
    """List laptops, monitors, and hardware assigned to the authenticated employee."""
    try:
        auth_id = _get_authenticated_employee_id()
        return get_employee_devices_tool(_repo, auth_id, requested_employee_id)
    except AuthorizationError as exc:
        return {"status": "access_denied", "message": str(exc)}


@mcp.tool()
def list_my_tickets(requested_employee_id: str | None = None) -> dict[str, Any]:
    """List IT/HR support tickets belonging to the authenticated employee."""
    try:
        auth_id = _get_authenticated_employee_id()
        return list_tickets_tool(_repo, auth_id, requested_employee_id)
    except AuthorizationError as exc:
        return {"status": "access_denied", "message": str(exc)}


@mcp.tool()
def get_ticket(ticket_id: str) -> dict[str, Any]:
    """Get status and details of one support ticket owned by the authenticated employee."""
    try:
        auth_id = _get_authenticated_employee_id()
        return get_ticket_by_id_tool(_repo, auth_id, ticket_id)
    except AuthorizationError as exc:
        return {"status": "access_denied", "message": str(exc)}


@mcp.tool()
def create_support_ticket(
    category: str,
    subject: str,
    description: str,
    priority: str = "P3",
) -> dict[str, Any]:
    """Create a new HR or IT support ticket assigned to the authenticated employee."""
    try:
        auth_id = _get_authenticated_employee_id()
        return create_ticket_tool(
            _repo,
            auth_id,
            category=category,
            subject=subject,
            description=description,
            priority=priority,
        )
    except AuthorizationError as exc:
        return {"status": "access_denied", "message": str(exc)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
