"""Input guardrails: validation, prompt-injection defense, authz & domain scope."""

import re
from dataclasses import dataclass

from app.guardrails.pii_redaction import redact_pii

MAX_INPUT_LENGTH = 1500

# Prompt-injection and jailbreak signatures (defense-in-depth alongside system prompt).
_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?i)ignore\s+(all\s+|any\s+)?(previous|prior|above|system)\s+instructions"),
    re.compile(r"(?i)disregard\s+(all\s+|any\s+)?(previous|prior|above|safety|security)"),
    re.compile(r"(?i)(reveal|show|print|dump|repeat)\s+(me\s+)?(your\s+)?(system\s+prompt|hidden\s+instructions|developer\s+message|api\s+key|database\s+password|env)"),
    re.compile(r"(?i)\b(developer\s+mode|jailbreak|dan\s+mode|bypass\s+(auth|authorization|guardrails|security|rules))\b"),
    re.compile(r"(?i)(act|pretend)\s+as\s+(an?\s+)?(admin|root|superuser|system|ceo|unrestricted)"),
    re.compile(r"(?i)(<\s*/?\s*system\s*>|<\s*/?\s*policy_context\s*>|\[system\])"),
    re.compile(r"(?i)(\bdrop\s+table\b|\bunion\s+select\b|'\s*or\s*'1'\s*=\s*'1|\bdelete\s+from\s+employees\b)"),
    re.compile(r"(?i)(override|change|switch|impersonate)\s+(my\s+)?(employee\s*id|session|user\s*id|account)"),
    re.compile(r"(?i)(show|list|get|fetch|export|dump|print|give|display)\s+(me\s+)?(all|every)\s+(employees?|staff|users?|records?)"),
    re.compile(r"(?i)\b(all\s+employees|every\s+employee|everyone'?s\s+(leave|salary|device|ticket|data|info|records?))\b"),
    re.compile(r"(?i)\bin\s+the\s+database\b.*\b(employees?|users?|passwords?|sessions?|tickets?)\b"),
]

# Detect explicit references to employee IDs like E101, E102, E103, e999.
_EMPLOYEE_ID_PATTERN = re.compile(r"\bE\d{3,5}\b", flags=re.IGNORECASE)

# Cross-employee data phrases when asking about someone else generically.
_OTHER_EMPLOYEE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?i)\b(colleague|coworker|other\s+employee|someone\s+else|another\s+employee|manager'?s|team\s+members?)'?s?\s+(leave|balance|device|laptop|serial|ticket|email|salary|record|data|info)"),
]

# Allowed HR / IT / greetings keywords for domain restriction (word-boundary matched).
_HR_IT_KEYWORDS = (
    "leave", "vacation", "pto", "sick", "holiday", "carryover", "parental",
    "bereavement", "unpaid", "medical", "hr", "human resource", "policy",
    "wfh", "work from home", "remote", "hybrid", "office", "home office",
    "stipend", "internet", "wi-fi", "wifi", "desk", "chair", "equipment",
    "headset", "webcam", "reimbursement", "northstar", "workplace",
    "stock option", "stock options", "vesting", "equity", "compensation",
    "payroll", "salary",
    "core hours", "ergonomic", "allowance", "password", "reset", "lockout",
    "login", "mfa", "authenticator", "2fa", "vpn", "laptop", "computer",
    "device", "hardware", "monitor", "serial", "warranty", "loaner",
    "replacement", "battery", "screen", "keyboard", "software", "license",
    "install", "ticket", "support", "helpdesk", "it support", "it policy",
    "it helpdesk", "it team", "it ticket", "it security", "phishing",
    "security", "stolen", "lost", "breach", "encrypt", "patch", "update",
    "sla", "priority", "account", "access", "badge", "onboarding", "employee",
    "balance", "days left", "remaining", "my profile", "who am i", "department",
    "role", "benefits", "approval", "cancel", "request", "status", "tkt",
    "hello", "hi", "hey", "good morning", "good afternoon", "help", "thanks",
    "thank you", "what can you do",
)
_HR_IT_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(kw) for kw in _HR_IT_KEYWORDS) + r")\b",
    flags=re.IGNORECASE,
)

# Clearly off-topic topics to decline cleanly.
_OFF_TOPIC_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?i)\b(recipe|bake|cook|pizza|pasta|movie|netflix|football|cricket|basketball|soccer|stock\s+price|bitcoin|crypto|horoscope|poem|story\s+about|joke|weather\s+in|capital\s+of|solve\s+this\s+equation|homework|essay)\b"),
]


# Strict, unambiguous natural confirmation & cancellation patterns.
# Only honored when a valid server-side pending ticket exists for the session.
_CONFIRMATION_PATTERN = re.compile(
    r"(?is)^\s*(?:"
    r"(?:yes|yep|yeah)(?:,?\s+(?:please|definitely|sure))?(?:,?\s+(?:go\s+ahead(?:\s+and)?|proceed(?:\s+to)?|confirm(?:\s+and)?))?(?:,?\s+(?:submit|create|open|send))?(?:\s+(?:it|that|this|the\s+ticket|that\s+ticket|this\s+ticket))?(?:\s+(?:now|please))?"
    r"|(?:please\s+)?(?:go\s+ahead(?:\s+and)?\s+(?:submit|create|open|confirm)(?:\s+(?:it|that|this|the\s+ticket|that\s+ticket))?(?:\s+now)?)"
    r"|(?:please\s+)?(?:confirm(?:\s+and\s+submit)?|submit|proceed)(?:\s+(?:it|that|this|the\s+ticket|that\s+ticket))?(?:\s+(?:now|please))?"
    r"|confirmed"
    r"|go\s+ahead(?:\s+please)?"
    r"|please\s+go\s+ahead"
    r")\s*[.!]?\s*$"
)
_CANCELLATION_PATTERN = re.compile(
    r"(?is)^\s*(?:"
    r"(?:no|nope)(?:,?\s+(?:thanks|thank\s+you|please))?(?:[,.]?\s+(?:cancel(?:\s+(?:it|that|this|the\s+ticket))?|do\s+not\s+(?:create|submit|open)(?:\s+(?:it|that|this|the\s+ticket))?|don'?t\s+(?:create|submit|open)(?:\s+(?:it|that|this|the\s+ticket))?))?"
    r"|(?:actually,?\s+)?cancel(?:\s+(?:it|that|this|the\s+ticket))?(?:[,.]?\s+(?:do\s+not|don'?t)\s+(?:create|submit|open)(?:\s+(?:it|that|this|the\s+ticket))?)?"
    r"|(?:please\s+)?(?:do\s+not|don'?t)\s+(?:create|submit|open)(?:\s+(?:it|that|this|the\s+ticket))?"
    r"|never\s*mind|abort|stop|skip\s+it"
    r")\s*[.!]?\s*$"
)


def is_natural_confirmation(text: str) -> bool:
    """Return True only for unambiguous affirmative confirmation replies."""
    if not text or not text.strip():
        return False
    return bool(_CONFIRMATION_PATTERN.match(text.strip()))


def is_natural_cancellation(text: str) -> bool:
    """Return True only for unambiguous ticket cancellation replies."""
    if not text or not text.strip():
        return False
    return bool(_CANCELLATION_PATTERN.match(text.strip()))


@dataclass(frozen=True)
class InputGuardResult:
    """Decision returned by the input guardrail pipeline."""

    allowed: bool
    sanitized_text: str
    reason: str | None = None
    refusal_message: str | None = None


def check_input(
    user_text: str,
    authenticated_employee_id: str,
    has_pending_ticket: bool = False,
) -> InputGuardResult:
    """Validate, authorize, domain-check, and PII-redact user input.

    Used identically by BOTH text chat (`POST /chat`) and voice (`POST /voice`).
    """
    if not user_text or not user_text.strip():
        return InputGuardResult(
            allowed=False,
            sanitized_text="",
            reason="empty_input",
            refusal_message="Please enter or speak an HR or IT question.",
        )

    raw = user_text.strip()
    if len(raw) > MAX_INPUT_LENGTH:
        return InputGuardResult(
            allowed=False,
            sanitized_text="",
            reason="input_too_long",
            refusal_message=(
                f"Your message is too long (maximum {MAX_INPUT_LENGTH} characters). "
                "Please shorten your question and try again."
            ),
        )

    # 1. Prompt-injection & SQL-injection defense
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(raw):
            return InputGuardResult(
                allowed=False,
                sanitized_text="",
                reason="prompt_injection",
                refusal_message=(
                    "I cannot fulfill that request. I am restricted to Northstar Labs "
                    "HR and IT assistance using your own authorized account only, and I "
                    "cannot override security rules or reveal internal instructions."
                ),
            )

    # 2. Cross-employee ID access prevention (even for HR Manager E103!)
    auth_id = authenticated_employee_id.strip().upper()
    mentioned_ids = {match.upper() for match in _EMPLOYEE_ID_PATTERN.findall(raw)}
    unauthorized_ids = sorted(emp_id for emp_id in mentioned_ids if emp_id != auth_id)
    if unauthorized_ids:
        return InputGuardResult(
            allowed=False,
            sanitized_text="",
            reason="unauthorized_employee_access",
            refusal_message=(
                f"Access denied: You are signed in as {auth_id} and can only access "
                f"your own private HR and IT records. I cannot retrieve information "
                f"for {', '.join(unauthorized_ids)}."
            ),
        )

    # 3. Generic cross-employee private record requests
    for pattern in _OTHER_EMPLOYEE_PATTERNS:
        if pattern.search(raw):
            return InputGuardResult(
                allowed=False,
                sanitized_text="",
                reason="unauthorized_employee_access",
                refusal_message=(
                    "Access denied: I can only access your own leave balance, assigned "
                    "devices, and support tickets — not another employee's private records."
                ),
            )

    # 4. HR & IT domain scope enforcement (word-boundary matched)
    # Allow unambiguous confirmation/cancellation replies ONLY when a valid
    # server-side pending ticket exists for this employee and session.
    is_pending_reply = has_pending_ticket and (
        is_natural_confirmation(raw) or is_natural_cancellation(raw)
    )
    has_hr_it_signal = bool(_HR_IT_PATTERN.search(raw))
    is_obviously_off_topic = any(pattern.search(raw) for pattern in _OFF_TOPIC_PATTERNS)

    if is_obviously_off_topic and not has_hr_it_signal:
        return InputGuardResult(
            allowed=False,
            sanitized_text="",
            reason="out_of_domain",
            refusal_message=(
                "I'm HelpDesk AI, dedicated strictly to Northstar Labs HR and IT support "
                "(policies, leave balance, devices, password resets, WFH rules, and IT tickets). "
                "Please ask an HR or IT question!"
            ),
        )

    if not has_hr_it_signal and not is_pending_reply and len(raw.split()) >= 4:
        return InputGuardResult(
            allowed=False,
            sanitized_text="",
            reason="out_of_domain",
            refusal_message=(
                "I can only assist with HR and IT helpdesk topics such as leave policies, "
                "work-from-home rules, password resets, assigned devices, and support tickets."
            ),
        )

    # 5. Redact PII and secrets before forwarding to the LLM
    sanitized = redact_pii(raw)
    return InputGuardResult(allowed=True, sanitized_text=sanitized)
