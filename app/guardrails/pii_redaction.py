"""PII and secret redaction utilities shared by inputs, outputs, and logs."""

import re

# Ordered patterns from highest specificity (secrets/IDs) to broader PII.
_REDACTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Groq / OpenAI style API keys & bearer tokens
    (re.compile(r"\bgsk_[A-Za-z0-9]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{16,}"), "Bearer [REDACTED_TOKEN]"),
    # Database connection strings with credentials
    (re.compile(r"postgres(?:ql)?://[^\s\"']+"), "[REDACTED_DATABASE_URL]"),
    # Explicit password/passcode assignments on the SAME line only.
    # Using `[ \t]*` instead of `\s*` prevents corrupting prose like "password:\n\n1. Open...".
    (
        re.compile(r"(?i)\b(password|passcode|api[_-]?key|secret)[ \t]*[:=][ \t]*['\"]?[^\s,'\"]+"),
        r"\1=[REDACTED_SECRET]",
    ),
    # US SSN / tax-style IDs (XXX-XX-XXXX)
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    # Credit-card-like 13–16 digit groups
    (re.compile(r"\b(?:\d[ -]*?){13,16}\b"), "[REDACTED_CARD]"),
    # Email addresses
    (re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    # Phone numbers (international or standard 10-digit formats)
    (
        re.compile(
            r"(?<!\w)(?:\+?\d{1,3}[\s.\-]?)?(?:\(\d{2,4}\)|\d{2,4})[\s.\-]?\d{3,4}[\s.\-]?\d{4}(?!\w)"
        ),
        "[REDACTED_PHONE]",
    ),
]


def redact_pii(text: str) -> str:
    """Mask emails, phone numbers, SSNs, card numbers, and secrets in ``text``."""
    if not text:
        return text
    redacted = text
    for pattern, replacement in _REDACTION_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def redact_for_log(text: str, max_length: int = 240) -> str:
    """Redact PII/secrets and truncate text before writing to application logs."""
    cleaned = redact_pii(text).replace("\r", " ").replace("\n", " ").strip()
    if len(cleaned) > max_length:
        return f"{cleaned[:max_length]}...[truncated]"
    return cleaned
