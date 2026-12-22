"""Tests for server-side session auth, authorization scoping, and MCP server tools."""

from datetime import datetime, timedelta, timezone

import pytest

from app.database.auth import (
    authenticate_and_create_session,
    hash_passcode,
    hash_session_token,
    logout_session,
    resolve_session,
    verify_passcode,
)
from app.mcp_server.tools import (
    AuthorizationError,
    create_ticket_tool,
    get_employee_devices_tool,
    get_leave_balance_tool,
    get_ticket_by_id_tool,
    list_tickets_tool,
)


def test_pbkdf2_passcode_verification() -> None:
    stored = hash_passcode("demo-e101")
    assert verify_passcode("demo-e101", stored) is True
    assert verify_passcode("wrong-passcode", stored) is False
    assert verify_passcode("demo-e101", "invalid-format") is False


def test_session_lifecycle_hash_and_logout(fake_repo) -> None:
    login = authenticate_and_create_session(fake_repo, "E102", "demo-e102")
    assert login is not None
    raw_token, profile = login
    assert profile["employee_id"] == "E102"
    assert profile["is_demo_auth"] is True

    # Raw token must NOT be stored verbatim — only its SHA-256 hash.
    assert raw_token not in fake_repo.sessions
    assert hash_session_token(raw_token) in fake_repo.sessions

    resolved = resolve_session(fake_repo, raw_token)
    assert resolved is not None
    assert resolved["employee_id"] == "E102"

    logout_session(fake_repo, raw_token)
    assert resolve_session(fake_repo, raw_token) is None


def test_expired_session_rejected(fake_repo) -> None:
    login = authenticate_and_create_session(fake_repo, "E101", "demo-e101")
    assert login is not None
    raw_token, _ = login
    token_hash = hash_session_token(raw_token)
    fake_repo.sessions[token_hash]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    assert resolve_session(fake_repo, raw_token) is None


def test_e102_can_read_own_leave_but_not_e101(fake_repo) -> None:
    own = get_leave_balance_tool(fake_repo, "E102")
    assert own["status"] == "ok"
    assert own["leave_balance"]["employee_id"] == "E102"
    assert own["leave_balance"]["annual_remaining"] == 18

    with pytest.raises(AuthorizationError):
        get_leave_balance_tool(fake_repo, "E102", requested_employee_id="E101")


def test_hr_manager_e103_has_no_unrestricted_access(fake_repo) -> None:
    with pytest.raises(AuthorizationError):
        get_leave_balance_tool(fake_repo, "E103", requested_employee_id="E101")
    with pytest.raises(AuthorizationError):
        get_employee_devices_tool(fake_repo, "E103", requested_employee_id="E102")
    with pytest.raises(AuthorizationError):
        list_tickets_tool(fake_repo, "E103", requested_employee_id="E101")
    other_ticket = get_ticket_by_id_tool(fake_repo, "E103", "TKT-1001")
    assert other_ticket["status"] == "not_found"


def test_ticket_creation_redacts_pii_and_scopes_owner(fake_repo) -> None:
    created = create_ticket_tool(
        fake_repo,
        "E102",
        category="Hardware Replacement",
        priority="P2",
        subject="Trackpad issue contact me@example.com",
        description="Laptop trackpad stopped responding; phone 555-888-9999.",
    )
    assert created["status"] == "ok"
    ticket = created["ticket"]
    assert ticket["employee_id"] == "E102"
    assert "me@example.com" not in ticket["subject"]
    assert "555-888-9999" not in ticket["description"]

    # E101 cannot view E102's newly created ticket
    denied = get_ticket_by_id_tool(fake_repo, "E101", ticket["ticket_id"])
    assert denied["status"] == "not_found"

    # Duplicate active ticket with identical category & subject is rejected cleanly
    dup = create_ticket_tool(
        fake_repo,
        "E102",
        category="Hardware Replacement",
        priority="P2",
        subject=ticket["subject"],
        description="Submitting the exact same issue twice.",
    )
    assert dup["status"] == "duplicate"
    assert dup["ticket"]["ticket_id"] == ticket["ticket_id"]


def test_mcp_server_registers_expected_tools() -> None:
    pytest.importorskip("mcp")
    from app.mcp_server.server import mcp

    tools = mcp._tool_manager.list_tools()
    tool_names = {tool.name for tool in tools}
    assert {
        "get_leave_balance",
        "get_assigned_devices",
        "list_my_tickets",
        "get_ticket",
        "create_support_ticket",
    }.issubset(tool_names)
