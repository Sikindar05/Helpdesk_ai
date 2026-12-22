"""Shared test fixtures with an in-memory repository mirroring init.sql."""

from datetime import datetime, timezone
from typing import Any

import pytest

from app.database.auth import hash_passcode
from app.database.connection import generate_ticket_id


class FakeHelpdeskRepository:
    """In-memory repository used to test auth, MCP tools, and API routes without Postgres."""

    def __init__(self) -> None:
        self.employees: dict[str, dict[str, Any]] = {
            "E101": {
                "employee_id": "E101",
                "full_name": "Aarav Patel",
                "email": "aarav.patel@northstar-demo.internal",
                "role": "Software Engineer",
                "department": "Engineering",
                "location": "Bengaluru",
                "passcode_hash": hash_passcode("demo-e101"),
                "is_active": True,
            },
            "E102": {
                "employee_id": "E102",
                "full_name": "Maya Lin",
                "email": "maya.lin@northstar-demo.internal",
                "role": "Data Scientist",
                "department": "Data Science",
                "location": "Austin",
                "passcode_hash": hash_passcode("demo-e102"),
                "is_active": True,
            },
            "E103": {
                "employee_id": "E103",
                "full_name": "Priya Sharma",
                "email": "priya.sharma@northstar-demo.internal",
                "role": "HR Manager",
                "department": "People & Culture",
                "location": "London",
                "passcode_hash": hash_passcode("demo-e103"),
                "is_active": True,
            },
        }
        self.leave_balances: dict[str, dict[str, Any]] = {
            "E101": {
                "employee_id": "E101",
                "annual_entitlement": 20,
                "annual_used": 6,
                "annual_remaining": 14,
                "sick_remaining": 10,
                "floating_remaining": 2,
                "carryover_remaining": 2,
            },
            "E102": {
                "employee_id": "E102",
                "annual_entitlement": 23,
                "annual_used": 5,
                "annual_remaining": 18,
                "sick_remaining": 12,
                "floating_remaining": 1,
                "carryover_remaining": 3,
            },
            "E103": {
                "employee_id": "E103",
                "annual_entitlement": 25,
                "annual_used": 14,
                "annual_remaining": 11,
                "sick_remaining": 9,
                "floating_remaining": 2,
                "carryover_remaining": 0,
            },
        }
        self.devices: list[dict[str, Any]] = [
            {"device_id": "DEV-101A", "employee_id": "E101", "device_type": "Laptop", "model_name": 'MacBook Pro 16" M3 Pro', "serial_number": "SN-NSL-10101", "status": "active"},
            {"device_id": "DEV-102A", "employee_id": "E102", "device_type": "Laptop", "model_name": "Lenovo ThinkPad P1 Gen 6", "serial_number": "SN-NSL-10202", "status": "active"},
            {"device_id": "DEV-103A", "employee_id": "E103", "device_type": "Laptop", "model_name": "Dell Latitude 7440", "serial_number": "SN-NSL-10303", "status": "active"},
        ]
        self.tickets: dict[str, dict[str, Any]] = {
            "TKT-1001": {"ticket_id": "TKT-1001", "employee_id": "E101", "category": "Hardware Replacement", "priority": "P3", "subject": "MacBook battery health below 65%", "description": "Synthetic demo ticket", "status": "in_progress"},
            "TKT-1002": {"ticket_id": "TKT-1002", "employee_id": "E102", "category": "Software Request", "priority": "P3", "subject": "Docker Desktop enterprise license", "description": "Synthetic demo ticket", "status": "open"},
            "TKT-1003": {"ticket_id": "TKT-1003", "employee_id": "E103", "category": "Access & MFA", "priority": "P2", "subject": "Backup FIDO2 security key", "description": "Synthetic demo ticket", "status": "resolved"},
        }
        self.sessions: dict[str, dict[str, Any]] = {}

    def ping(self) -> bool:
        return True

    def list_public_demo_accounts(self) -> list[dict[str, str]]:
        return [
            {
                "employee_id": emp["employee_id"],
                "role": emp["role"],
                "department": emp["department"],
            }
            for emp in sorted(self.employees.values(), key=lambda x: x["employee_id"])
        ]

    def get_employee_auth_record(self, employee_id: str) -> dict[str, Any] | None:
        return self.employees.get(employee_id.upper())

    def get_employee_profile(self, employee_id: str) -> dict[str, Any] | None:
        emp = self.employees.get(employee_id.upper())
        if not emp:
            return None
        return {
            "employee_id": emp["employee_id"],
            "full_name": emp["full_name"],
            "role": emp["role"],
            "department": emp["department"],
            "location": emp["location"],
        }

    def create_session(self, token_hash: str, employee_id: str, expires_at: datetime) -> None:
        self.sessions[token_hash] = {
            "employee_id": employee_id,
            "expires_at": expires_at,
            "revoked_at": None,
        }

    def get_active_session_employee(self, token_hash: str) -> dict[str, Any] | None:
        sess = self.sessions.get(token_hash)
        if not sess:
            return None
        if sess["revoked_at"] is not None:
            return None
        if sess["expires_at"] <= datetime.now(timezone.utc):
            return None
        profile = self.get_employee_profile(sess["employee_id"])
        if profile:
            profile["expires_at"] = sess["expires_at"].isoformat()
        return profile

    def revoke_session(self, token_hash: str) -> None:
        if token_hash in self.sessions:
            self.sessions[token_hash]["revoked_at"] = datetime.now(timezone.utc)

    def get_leave_balance(self, employee_id: str) -> dict[str, Any] | None:
        bal = self.leave_balances.get(employee_id.upper())
        return dict(bal) if bal else None

    def get_assigned_devices(self, employee_id: str) -> list[dict[str, Any]]:
        return [dict(d) for d in self.devices if d["employee_id"] == employee_id.upper()]

    def list_tickets(self, employee_id: str) -> list[dict[str, Any]]:
        return [
            dict(t) for t in self.tickets.values() if t["employee_id"] == employee_id.upper()
        ]

    def get_ticket_by_id(self, employee_id: str, ticket_id: str) -> dict[str, Any] | None:
        ticket = self.tickets.get(ticket_id.strip().upper())
        if not ticket or ticket["employee_id"] != employee_id.upper():
            return None
        return dict(ticket)

    def create_ticket(
        self,
        employee_id: str,
        category: str,
        priority: str,
        subject: str,
        description: str,
    ) -> dict[str, Any]:
        ticket_id = generate_ticket_id()
        ticket = {
            "ticket_id": ticket_id,
            "employee_id": employee_id.upper(),
            "category": category,
            "priority": priority,
            "subject": subject,
            "description": description,
            "status": "open",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self.tickets[ticket_id] = ticket
        return dict(ticket)


@pytest.fixture
def fake_repo() -> FakeHelpdeskRepository:
    return FakeHelpdeskRepository()
