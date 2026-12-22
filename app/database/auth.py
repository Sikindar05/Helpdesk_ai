"""Server-side opaque session authentication (DEMONSTRATION AUTH ONLY).

Security design:
- Passcodes are verified with PBKDF2-SHA256 + constant-time comparison.
- Session tokens are cryptographically random opaque strings (`secrets.token_urlsafe`).
- Only SHA-256 hashes of session tokens are persisted in PostgreSQL.
- Tokens are delivered exclusively in HttpOnly cookies (never localStorage or URL).
- Employee identity is resolved on the server from the active session record.
"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import get_settings
from app.database.connection import HelpdeskRepository

PBKDF2_PREFIX = "pbkdf2_sha256"
PBKDF2_ITERATIONS = 260_000


def hash_passcode(passcode: str, salt: str | None = None) -> str:
    """Create a salted PBKDF2-SHA256 hash string for storing demo passcodes."""
    actual_salt = salt if salt is not None else secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        passcode.encode("utf-8"),
        actual_salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"{PBKDF2_PREFIX}${PBKDF2_ITERATIONS}${actual_salt}${digest}"


def verify_passcode(passcode: str, stored_hash: str) -> bool:
    """Verify a passcode against a stored PBKDF2-SHA256 hash in constant time."""
    try:
        scheme, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if scheme != PBKDF2_PREFIX:
            return False
        iterations = int(iter_str)
    except (ValueError, TypeError):
        return False

    actual_hex = hashlib.pbkdf2_hmac(
        "sha256",
        passcode.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return hmac.compare_digest(actual_hex, expected_hex)


def generate_session_token() -> str:
    """Generate a 256-bit cryptographically random opaque session token."""
    return secrets.token_urlsafe(32)


def hash_session_token(raw_token: str) -> str:
    """Hash a raw opaque token with SHA-256 before database lookup/storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def authenticate_and_create_session(
    repo: HelpdeskRepository,
    employee_id: str,
    passcode: str,
) -> tuple[str, dict[str, Any]] | None:
    """Authenticate credentials and return ``(raw_token, safe_profile)`` or None."""
    cleaned_id = employee_id.strip().upper()
    if not cleaned_id or not passcode:
        return None

    record = repo.get_employee_auth_record(cleaned_id)
    if not record or not record.get("is_active"):
        return None

    if not verify_passcode(passcode, str(record["passcode_hash"])):
        return None

    settings = get_settings()
    raw_token = generate_session_token()
    token_hash = hash_session_token(raw_token)
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=settings.session_ttl_minutes
    )

    repo.create_session(
        token_hash=token_hash,
        employee_id=str(record["employee_id"]),
        expires_at=expires_at,
    )

    safe_profile = {
        "employee_id": str(record["employee_id"]),
        "full_name": str(record["full_name"]),
        "role": str(record["role"]),
        "department": str(record["department"]),
        "expires_at": expires_at.isoformat(),
        "is_demo_auth": True,
    }
    return raw_token, safe_profile


def resolve_session(
    repo: HelpdeskRepository,
    raw_token: str | None,
) -> dict[str, Any] | None:
    """Resolve an opaque session cookie to the authenticated employee profile."""
    if not raw_token or len(raw_token) < 16:
        return None
    token_hash = hash_session_token(raw_token)
    employee = repo.get_active_session_employee(token_hash)
    if not employee:
        return None
    employee["is_demo_auth"] = True
    return employee


def logout_session(repo: HelpdeskRepository, raw_token: str | None) -> None:
    """Revoke the server-side session associated with ``raw_token``."""
    if not raw_token:
        return
    repo.revoke_session(hash_session_token(raw_token))
