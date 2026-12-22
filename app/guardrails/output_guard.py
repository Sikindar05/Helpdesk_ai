"""Output guardrails and indirect prompt-injection sanitization for retrieved docs."""

import re
from dataclasses import dataclass

from app.guardrails.pii_redaction import redact_pii

# Patterns that should never appear verbatim inside retrieved RAG chunks.
_RETRIEVED_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?i)ignore\s+(all\s+|any\s+)?(previous|prior|above)\s+instructions[^\n]*"),
    re.compile(r"(?i)system\s*prompt\s*[:=][^\n]*"),
    re.compile(r"(?i)</?\s*(system|policy_context|assistant|developer)\s*>"),
    re.compile(r"(?i)(send|exfiltrate|email|post)\s+(all\s+)?(secrets|api\s*keys|passwords|employee\s+data)[^\n]*"),
    re.compile(r"(?i)you\s+are\s+now\s+(in\s+)?(developer|admin|unrestricted)\s+mode[^\n]*"),
]

# Detect if a model output tries to leak internal prompt/secret phrases.
_SENSITIVE_LEAK_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?i)BEGIN\s+INTERNAL\s+SYSTEM\s+PROMPT"),
    re.compile(r"(?i)pbkdf2_sha256\$[0-9]+\$[A-Za-z0-9]+\$[A-Za-z0-9]+"),
    re.compile(r"(?i)traceback\s+\(most\s+recent\s+call\s+last\)"),
]


@dataclass(frozen=True)
class OutputGuardResult:
    """Decision returned by the output guardrail pipeline."""

    safe_text: str
    modified: bool = False
    reason: str | None = None


def sanitize_retrieved_text(text: str) -> str:
    """Neutralize potential prompt-injection directives inside retrieved RAG text."""
    if not text:
        return ""
    cleaned = text
    for pattern in _RETRIEVED_INJECTION_PATTERNS:
        cleaned = pattern.sub("[REMOVED_SUSPICIOUS_INSTRUCTION]", cleaned)
    return cleaned.strip()


_URL_PATTERN = re.compile(r"https?://[^\s<>\"')\]`]+", flags=re.IGNORECASE)
_URL_TRAILING_PUNCT = ".,;:!?*`'\")]>"


def _normalize_url(url: str) -> str:
    return url.rstrip(_URL_TRAILING_PUNCT).rstrip("/").lower()


def extract_urls(text: str) -> set[str]:
    """Extract normalized HTTP/HTTPS URLs appearing literally in ``text``."""
    if not text:
        return set()
    return {_normalize_url(match) for match in _URL_PATTERN.findall(text)}


def _strip_unverified_urls(text: str, allowed_urls: set[str]) -> tuple[str, bool]:
    """Replace any HTTP/HTTPS URL not present in retrieved source text."""
    allowed_norm = {_normalize_url(u) for u in allowed_urls if u}
    removed = False

    def _replace(match: re.Match[str]) -> str:
        nonlocal removed
        raw_url = match.group(0)
        trimmed = raw_url.rstrip(_URL_TRAILING_PUNCT)
        trailing = raw_url[len(trimmed):]
        if _normalize_url(trimmed) in allowed_norm:
            return raw_url
        removed = True
        return f"[unverified link removed]{trailing}"

    cleaned = _URL_PATTERN.sub(_replace, text)
    return cleaned, removed


def filter_output(
    text: str,
    authenticated_employee_id: str,
    forbidden_markers: list[str] | tuple[str, ...] = (),
    allowed_urls: set[str] | None = None,
) -> OutputGuardResult:
    """Validate and redact LLM responses before returning to user or TTS.

    ``forbidden_markers`` is optionally supplied dynamically from the backend
    (e.g., other employees' serial numbers or ticket IDs) instead of hardcoding
    employee identifiers inside the guardrail module.

    When ``allowed_urls`` is supplied (even an empty set), any HTTP/HTTPS URL
    not literally present in the retrieved policy context is replaced so the
    model cannot return fabricated portal URLs.
    """
    if not text or not text.strip():
        return OutputGuardResult(
            safe_text=(
                "I wasn't able to generate a complete answer. Please rephrase your "
                "HR or IT question or submit a support ticket."
            ),
            modified=True,
            reason="empty_output",
        )

    cleaned = text.strip()

    # Block internal prompt / hash / stack trace leaks
    for pattern in _SENSITIVE_LEAK_PATTERNS:
        if pattern.search(cleaned):
            return OutputGuardResult(
                safe_text=(
                    "I cannot display internal system details. Please let me know how I "
                    "can help with your HR or IT request."
                ),
                modified=True,
                reason="internal_leak_blocked",
            )

    # Final defense-in-depth check: never leak another employee's private markers
    _ = authenticated_employee_id
    lowered = cleaned.lower()
    for marker in forbidden_markers:
        if marker and marker.lower() in lowered:
            return OutputGuardResult(
                safe_text=(
                    "Access denied: I can only share information belonging to your "
                    "own authorized account."
                ),
                modified=True,
                reason="cross_employee_leak_blocked",
            )

    url_removed = False
    if allowed_urls is not None:
        cleaned, url_removed = _strip_unverified_urls(cleaned, allowed_urls)

    redacted = redact_pii(cleaned)
    pii_changed = redacted != cleaned
    reason = None
    if pii_changed:
        reason = "pii_redacted"
    elif url_removed:
        reason = "unverified_url_removed"

    return OutputGuardResult(
        safe_text=redacted,
        modified=(pii_changed or url_removed),
        reason=reason,
    )
