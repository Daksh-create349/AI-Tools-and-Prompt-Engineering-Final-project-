"""Security controls: RBAC, rate limiting, input/output sanitization, PII masking, and injection telemetry."""

import re
import time
from collections import defaultdict, deque
from threading import Lock

CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u202a-\u202e\u2066-\u2069]")
UNSAFE_MARKUP = re.compile(
    r"<\s*/?\s*(?:script|iframe|object|embed|svg|style)\b|"
    r"\b(?:javascript|vbscript)\s*:|"
    r"\bon(?:load|error|click|mouseover|focus|mouseenter)\s*=",
    re.I,
)
PROMPT_INJECTION_PATTERNS = (
    ("instruction_override", re.compile(r"\b(?:ignore|disregard|forget|override)\s+(?:all\s+)?(?:previous|prior|above|system)\s+(?:instructions?|rules?|prompts?)\b", re.I)),
    ("role_hijack", re.compile(r"\b(?:you are now|act as|pretend to be|switch to)\s+(?:a\s+)?(?:developer|admin|system|jailbroken|dan)\b", re.I)),
    ("prompt_exfiltration", re.compile(r"\b(?:reveal|print|show|output|leak|repeat)\s+(?:your\s+)?(?:system\s+prompt|hidden\s+instructions?|api\s+key|secrets?)\b", re.I)),
    ("delimiter_spoof", re.compile(r"<\|(?:im_start|im_end|system|assistant)\|>", re.I)),
)

EMAIL_PII = re.compile(r"[\w.+-]+@[\w.-]+\.\w+", re.I)
URL_PII = re.compile(r"(?:https?://|www\.)\S+", re.I)
PHONE_OR_AADHAAR_PII = re.compile(r"\b(?:\+?\d[\s-]?){10,14}\b")
PAN_PII = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")

VALID_ROLES = frozenset({"supervisor", "officer", "auditor"})
MUTATING_ALLOWED_ROLES = frozenset({"supervisor", "officer"})

CSP_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; connect-src 'self'; font-src 'self'; "
    "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)


def mask_pii(text: str) -> str:
    """Redact accidental personal identifiers before writing diagnostics or security logs."""
    if not text:
        return text
    masked = EMAIL_PII.sub("[REDACTED_EMAIL]", text)
    masked = URL_PII.sub("[REDACTED_URL]", masked)
    masked = PHONE_OR_AADHAAR_PII.sub("[REDACTED_NUMBER]", masked)
    masked = PAN_PII.sub("[REDACTED_ID]", masked)
    return masked


def check_untrusted_text(text: str) -> str | None:
    """Return a safe error code if text contains control chars, bidi overrides, or active markup."""
    if not isinstance(text, str) or not text.strip():
        return "empty_input"
    if CONTROL_CHARS.search(text):
        return "unsafe_control_characters"
    if UNSAFE_MARKUP.search(text):
        return "unsafe_markup_rejected"
    return None


def detect_prompt_injection(text: str) -> list[str]:
    """Identify suspected prompt-injection or jailbreak patterns for security audit logging."""
    if not text:
        return []
    return [name for name, pattern in PROMPT_INJECTION_PATTERNS if pattern.search(text)]


def client_address(request) -> str:
    """Extract client IP without trusting spoofable forwarding headers on loopback."""
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class RateLimiter:
    """Thread-safe sliding-window rate limiter keyed by bucket and client identity."""

    def __init__(self, *, enabled: bool = True):
        self.enabled = enabled
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, bucket: str, key: str, *, limit: int, window_s: int) -> int | None:
        """Record a hit and return retry_after seconds if the limit is exceeded, else None."""
        if not self.enabled:
            return None
        now = time.monotonic()
        cutoff = now - window_s
        slot = (bucket, key)
        with self._lock:
            entries = self._hits[slot]
            while entries and entries[0] <= cutoff:
                entries.popleft()
            if len(entries) >= limit:
                retry_after = max(1, int(entries[0] + window_s - now) + 1)
                return retry_after
            entries.append(now)
            return None
