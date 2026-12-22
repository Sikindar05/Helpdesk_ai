"""Reusable, strictly authorized HelpDesk tool implementations backing MCP & ADK.

Every private operation requires ``authenticated_employee_id`` resolved on the
server from the verified HttpOnly session cookie (or trusted MCP server env).
Even HR Manager E103 cannot access another employee's private records.
"""

import logging
import re
from typing import Any

from app.database.connection import DuplicateTicketError, HelpdeskRepository
from app.guardrails.pii_redaction import redact_pii

logger = logging.getLogger(__name__)

# Minimal domain normalization to catch rephrased duplicates without false positives.
_STOPWORDS = frozenset({
    "a", "an", "the", "my", "our", "your", "is", "are", "was", "be", "to",
    "for", "of", "on", "in", "at", "with", "and", "or", "it", "this", "that",
    "issue", "problem", "request", "support", "ticket", "help", "please",
    "need", "needs", "having", "about", "cannot", "cant",
})
_SYNONYMS: dict[str, str] = {
    "display": "screen",
    "flicker": "flickering",
    "flickers": "flickering",
    "drain": "draining",
    "drains": "draining",
    "notebook": "laptop",
}
DUPLICATE_JACCARD_THRESHOLD = 0.60


def _normalize_subject_tokens(subject: str) -> frozenset[str]:
    """Extract normalized content tokens from a ticket subject."""
    words = re.findall(r"[a-z0-9]+", (subject or "").lower())
    tokens = {
        _SYNONYMS.get(w, w)
        for w in words
        if w not in _STOPWORDS and len(w) > 1
    }
    return frozenset(tokens)


def _is_similar_active_ticket(
    existing: dict[str, Any],
    category: str,
    subject: str,
) -> bool:
    """Return True if an active ticket matches the same employee's issue."""
    if str(existing.get("status", "")).lower() not in ("open", "in_progress"):
        return False
    if str(existing.get("category", "")).strip().lower() != category.lower():
        return False

    existing_subject = str(existing.get("subject", "")).strip().lower()
    target_subject = subject.strip().lower()
    if existing_subject == target_subject:
        return True

    existing_tokens = _normalize_subject_tokens(existing_subject)
    target_tokens = _normalize_subject_tokens(target_subject)
    if not existing_tokens or not target_tokens:
        return False
    if existing_tokens == target_tokens:
        return True

    overlap = len(existing_tokens & target_tokens)
    union = len(existing_tokens | target_tokens)
    if overlap >= 2 and union > 0 and (overlap / union) >= DUPLICATE_JACCARD_THRESHOLD:
        return True
    return False

VALID_CATEGORIES = (
    "Hardware Replacement",
    "Access & MFA",
    "Software Request",
    "VPN & Network",
    "Security Incident",
    "HR Inquiry",
    "General IT",
)
VALID_PRIORITIES = ("P1", "P2", "P3", "P4")


class AuthorizationError(PermissionError):
    """Raised when an action attempts cross-employee unauthorized access."""


def enforce_employee_scope(
    authenticated_employee_id: str,
    requested_employee_id: str | None = None,
) -> str:
    """Verify the caller is accessing strictly their own employee record."""
    auth_id = (authenticated_employee_id or "").strip().upper()
    if not auth_id:
        raise AuthorizationError("Authentication required.")

    if requested_employee_id is not None:
        target_id = requested_employee_id.strip().upper()
        if target_id and target_id != auth_id:
            logger.warning(
                "Blocked cross-employee access attempt: auth=%s target=%s",
                auth_id,
                target_id,
            )
            raise AuthorizationError(
                f"Access denied: employee {auth_id} cannot access records for {target_id}."
            )
    return auth_id


def get_leave_balance_tool(
    repo: HelpdeskRepository,
    authenticated_employee_id: str,
    requested_employee_id: str | None = None,
) -> dict[str, Any]:
    """Retrieve the authenticated employee's own leave balance."""
    scoped_id = enforce_employee_scope(authenticated_employee_id, requested_employee_id)
    balance = repo.get_leave_balance(scoped_id)
    if not balance:
        return {"status": "not_found", "message": "No leave balance record found."}
    return {"status": "ok", "leave_balance": balance}


def get_employee_devices_tool(
    repo: HelpdeskRepository,
    authenticated_employee_id: str,
    requested_employee_id: str | None = None,
) -> dict[str, Any]:
    """Retrieve hardware devices assigned strictly to the authenticated employee."""
    scoped_id = enforce_employee_scope(authenticated_employee_id, requested_employee_id)
    devices = repo.get_assigned_devices(scoped_id)
    return {"status": "ok", "employee_id": scoped_id, "devices": devices}


def list_tickets_tool(
    repo: HelpdeskRepository,
    authenticated_employee_id: str,
    requested_employee_id: str | None = None,
) -> dict[str, Any]:
    """List support tickets owned strictly by the authenticated employee."""
    scoped_id = enforce_employee_scope(authenticated_employee_id, requested_employee_id)
    tickets = repo.list_tickets(scoped_id)
    return {"status": "ok", "employee_id": scoped_id, "tickets": tickets}


def get_ticket_by_id_tool(
    repo: HelpdeskRepository,
    authenticated_employee_id: str,
    ticket_id: str,
) -> dict[str, Any]:
    """Retrieve a single ticket ONLY if owned by the authenticated employee."""
    scoped_id = enforce_employee_scope(authenticated_employee_id)
    cleaned_ticket = (ticket_id or "").strip().upper()
    if not cleaned_ticket:
        return {"status": "invalid_input", "message": "Ticket ID is required."}

    ticket = repo.get_ticket_by_id(scoped_id, cleaned_ticket)
    if not ticket:
        # Generic response avoids leaking whether another employee owns that ticket ID.
        return {
            "status": "not_found",
            "message": f"No ticket '{cleaned_ticket}' was found under your account.",
        }
    return {"status": "ok", "ticket": ticket}


def create_ticket_tool(
    repo: HelpdeskRepository,
    authenticated_employee_id: str,
    category: str,
    subject: str,
    description: str,
    priority: str = "P3",
) -> dict[str, Any]:
    """Create a support ticket owned strictly by the authenticated employee."""
    scoped_id = enforce_employee_scope(authenticated_employee_id)

    clean_subject = redact_pii((subject or "").strip())
    clean_description = redact_pii((description or "").strip())
    if len(clean_subject) < 4:
        return {
            "status": "invalid_input",
            "message": "Ticket subject must be at least 4 characters.",
        }
    if len(clean_description) < 8:
        return {
            "status": "invalid_input",
            "message": "Ticket description must be at least 8 characters.",
        }

    normalized_category = category.strip() if category else "General IT"
    if normalized_category not in VALID_CATEGORIES:
        normalized_category = "General IT"

    normalized_priority = (priority or "P3").strip().upper()
    if normalized_priority not in VALID_PRIORITIES:
        normalized_priority = "P3"

    # Prevent duplicate open/in-progress tickets (exact or strongly rephrased)
    target_subject = clean_subject[:160]
    for existing in repo.list_tickets(scoped_id):
        if _is_similar_active_ticket(existing, normalized_category, target_subject):
            return {
                "status": "duplicate",
                "message": (
                    f"An active ticket ({existing.get('ticket_id')}) for a similar "
                    "issue in this category already exists under your account."
                ),
                "ticket": existing,
            }

    try:
        ticket = repo.create_ticket(
            employee_id=scoped_id,
            category=normalized_category,
            priority=normalized_priority,
            subject=target_subject,
            description=clean_description[:2000],
        )
    except DuplicateTicketError as exc:
        return {
            "status": "duplicate",
            "message": "An active ticket for this issue already exists under your account.",
            "ticket": exc.existing_ticket,
        }
    return {"status": "ok", "ticket": ticket}
