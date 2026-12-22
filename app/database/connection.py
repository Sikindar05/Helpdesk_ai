"""PostgreSQL repository with strictly parameterized, employee-scoped queries."""

import logging
import secrets
from datetime import datetime, timezone
from typing import Any, Protocol

import psycopg
from psycopg.rows import dict_row

from app.config import get_settings

logger = logging.getLogger(__name__)


class DuplicateTicketError(RuntimeError):
    """Raised when a concurrent insert violates the active-ticket unique index."""

    def __init__(self, existing_ticket: dict[str, Any] | None = None) -> None:
        super().__init__("Duplicate active ticket already exists.")
        self.existing_ticket = existing_ticket


class HelpdeskRepository(Protocol):
    """Repository contract implemented by PostgreSQL (and fakes in unit tests)."""

    def ping(self) -> bool: ...
    def list_public_demo_accounts(self) -> list[dict[str, str]]: ...
    def get_employee_auth_record(self, employee_id: str) -> dict[str, Any] | None: ...
    def get_employee_profile(self, employee_id: str) -> dict[str, Any] | None: ...
    def create_session(self, token_hash: str, employee_id: str, expires_at: datetime) -> None: ...
    def get_active_session_employee(self, token_hash: str) -> dict[str, Any] | None: ...
    def revoke_session(self, token_hash: str) -> None: ...
    def get_leave_balance(self, employee_id: str) -> dict[str, Any] | None: ...
    def get_assigned_devices(self, employee_id: str) -> list[dict[str, Any]]: ...
    def list_tickets(self, employee_id: str) -> list[dict[str, Any]]: ...
    def get_ticket_by_id(self, employee_id: str, ticket_id: str) -> dict[str, Any] | None: ...
    def create_ticket(
        self,
        employee_id: str,
        category: str,
        priority: str,
        subject: str,
        description: str,
    ) -> dict[str, Any]: ...


def _serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    """Convert date/datetime values to ISO strings for JSON & MCP responses."""
    serialized: dict[str, Any] = {}
    for key, value in row.items():
        if hasattr(value, "isoformat"):
            serialized[key] = value.isoformat()
        else:
            serialized[key] = value
    return serialized


def generate_ticket_id() -> str:
    """Generate a compact non-sequential ticket ID (e.g., TKT-A1B2C3)."""
    return f"TKT-{secrets.token_hex(3).upper()}"


class PostgresRepository:
    """Parameterized PostgreSQL data access layer enforcing least-privilege scoping."""

    def __init__(self, database_url: str | None = None) -> None:
        settings = get_settings()
        self._dsn = database_url or settings.database_url.get_secret_value()

    def _connect(self) -> psycopg.Connection[dict[str, Any]]:
        return psycopg.connect(self._dsn, row_factory=dict_row, connect_timeout=5)

    def ping(self) -> bool:
        """Return True if PostgreSQL accepts a lightweight health query."""
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 AS ok")
                    row = cur.fetchone()
                    return bool(row and row["ok"] == 1)
        except Exception as exc:
            logger.warning("PostgreSQL ping failed: %s", type(exc).__name__)
            return False

    def list_public_demo_accounts(self) -> list[dict[str, str]]:
        """Return non-sensitive demo account labels for the login picker."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT employee_id, role, department
                    FROM employees
                    WHERE is_active = TRUE
                    ORDER BY employee_id ASC
                    """
                )
                return [
                    {
                        "employee_id": str(row["employee_id"]),
                        "role": str(row["role"]),
                        "department": str(row["department"]),
                    }
                    for row in cur.fetchall()
                ]

    def get_employee_auth_record(self, employee_id: str) -> dict[str, Any] | None:
        """Fetch employee ID, status, and PBKDF2 hash solely for server-side login."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT employee_id, full_name, role, department, passcode_hash, is_active
                    FROM employees
                    WHERE employee_id = %s
                    """,
                    (employee_id.upper(),),
                )
                row = cur.fetchone()
                return dict(row) if row else None

    def get_employee_profile(self, employee_id: str) -> dict[str, Any] | None:
        """Return safe employee identity fields (no password hash or personal email)."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT employee_id, full_name, role, department, location
                    FROM employees
                    WHERE employee_id = %s AND is_active = TRUE
                    """,
                    (employee_id,),
                )
                row = cur.fetchone()
                return _serialize_row(dict(row)) if row else None

    def create_session(
        self,
        token_hash: str,
        employee_id: str,
        expires_at: datetime,
    ) -> None:
        """Store a SHA-256 hashed opaque session token."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO sessions (token_hash, employee_id, expires_at)
                    VALUES (%s, %s, %s)
                    """,
                    (token_hash, employee_id, expires_at),
                )
            conn.commit()

    def get_active_session_employee(self, token_hash: str) -> dict[str, Any] | None:
        """Resolve an active, non-expired, non-revoked session to its employee."""
        now = datetime.now(timezone.utc)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT e.employee_id, e.full_name, e.role, e.department, e.location,
                           s.expires_at
                    FROM sessions s
                    INNER JOIN employees e ON e.employee_id = s.employee_id
                    WHERE s.token_hash = %s
                      AND s.revoked_at IS NULL
                      AND s.expires_at > %s
                      AND e.is_active = TRUE
                    """,
                    (token_hash, now),
                )
                row = cur.fetchone()
                return _serialize_row(dict(row)) if row else None

    def revoke_session(self, token_hash: str) -> None:
        """Revoke an existing session token (idempotent)."""
        now = datetime.now(timezone.utc)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE sessions
                    SET revoked_at = %s
                    WHERE token_hash = %s AND revoked_at IS NULL
                    """,
                    (now, token_hash),
                )
            conn.commit()

    def get_leave_balance(self, employee_id: str) -> dict[str, Any] | None:
        """Fetch leave balance scoped strictly to ``employee_id``."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT employee_id, annual_entitlement, annual_used,
                           annual_remaining, sick_remaining, floating_remaining,
                           carryover_remaining, updated_at
                    FROM leave_balances
                    WHERE employee_id = %s
                    """,
                    (employee_id,),
                )
                row = cur.fetchone()
                return _serialize_row(dict(row)) if row else None

    def get_assigned_devices(self, employee_id: str) -> list[dict[str, Any]]:
        """Fetch assigned hardware devices scoped strictly to ``employee_id``."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT device_id, employee_id, device_type, model_name,
                           serial_number, os_version, issued_date, warranty_until, status
                    FROM devices
                    WHERE employee_id = %s
                    ORDER BY issued_date DESC
                    """,
                    (employee_id,),
                )
                return [_serialize_row(dict(row)) for row in cur.fetchall()]

    def list_tickets(self, employee_id: str) -> list[dict[str, Any]]:
        """List support tickets owned strictly by ``employee_id``."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT ticket_id, employee_id, category, priority,
                           subject, description, status, created_at, updated_at
                    FROM tickets
                    WHERE employee_id = %s
                    ORDER BY created_at DESC
                    """,
                    (employee_id,),
                )
                return [_serialize_row(dict(row)) for row in cur.fetchall()]

    def get_ticket_by_id(
        self,
        employee_id: str,
        ticket_id: str,
    ) -> dict[str, Any] | None:
        """Fetch a single ticket ONLY if it belongs to ``employee_id``."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT ticket_id, employee_id, category, priority,
                           subject, description, status, created_at, updated_at
                    FROM tickets
                    WHERE ticket_id = %s AND employee_id = %s
                    """,
                    (ticket_id.strip().upper(), employee_id),
                )
                row = cur.fetchone()
                return _serialize_row(dict(row)) if row else None

    def create_ticket(
        self,
        employee_id: str,
        category: str,
        priority: str,
        subject: str,
        description: str,
    ) -> dict[str, Any]:
        """Create a support ticket assigned strictly to ``employee_id``."""
        ticket_id = generate_ticket_id()
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO tickets (
                            ticket_id, employee_id, category, priority,
                            subject, description, status
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, 'open')
                        RETURNING ticket_id, employee_id, category, priority,
                                  subject, description, status, created_at, updated_at
                        """,
                        (ticket_id, employee_id, category, priority, subject, description),
                    )
                    row = cur.fetchone()
                conn.commit()
            except psycopg.errors.UniqueViolation as exc:
                conn.rollback()
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT ticket_id, employee_id, category, priority,
                               subject, description, status, created_at, updated_at
                        FROM tickets
                        WHERE employee_id = %s
                          AND LOWER(category) = LOWER(%s)
                          AND LOWER(subject) = LOWER(%s)
                          AND status IN ('open', 'in_progress')
                        LIMIT 1
                        """,
                        (employee_id, category, subject),
                    )
                    existing = cur.fetchone()
                raise DuplicateTicketError(
                    _serialize_row(dict(existing)) if existing else None
                ) from exc
            if not row:
                raise RuntimeError("Failed to create support ticket.")
            return _serialize_row(dict(row))
