import re

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"AIza[0-9A-Za-z_-]{20,}"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"AQ\.[0-9A-Za-z_-]{20,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._-]+"), r"\1[REDACTED_TOKEN]"),
    (re.compile(r"(?i)([?&](?:key|api_key|token)=)[^&\s]+"), r"\1[REDACTED]"),
    (re.compile(r"(postgresql(?:\+asyncpg)?://)[^@\s]+@"), r"\1[REDACTED]@"),
)


def redact_secrets(text: str) -> str:
    """Mask API keys, bearer tokens, and DB credentials in logs or error messages."""
    sanitized = text
    for pattern, replacement in _SECRET_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized
