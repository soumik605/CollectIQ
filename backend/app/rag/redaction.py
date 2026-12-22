"""Remove secrets from text before it is embedded or sent to Gemini.

Google may use free-tier data to improve its products, so tokens, passwords, keys and secret
variable values must never leave the backend. Redaction errs on the side of removing too much.
`{{placeholders}}` are kept: they name a variable without revealing its value.
"""

import json
import re
from typing import Any

REDACTED = "[redacted]"

# Names of fields, headers, parameters and variables whose values are secret.
_SECRET_NAME = re.compile(
    r"pass(word|wd|phrase)?|secret|token|api[-_]?key|apikey|auth|credential|session|cookie"
    r"|signature|private[-_]?key|access[-_]?key|client[-_]?secret|(^|[-_])(otp|pin)($|[-_])",
    re.IGNORECASE,
)
_PLACEHOLDER = re.compile(r"^\s*\{\{[^{}]+\}\}\s*$")

# Patterns that look like secrets wherever they appear.
_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # JSON Web Tokens.
    (re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*"), REDACTED),
    # "Bearer abc…" or "Basic abc…", but not "Bearer {{token}}".
    (
        re.compile(r"\b(Bearer|Basic|Token)\s+[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE),
        rf"\1 {REDACTED}",
    ),
    # Well-known key formats: Google, AWS, GitHub, Slack, Stripe and OpenAI-style keys.
    (re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"), REDACTED),
    (re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"), REDACTED),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"), REDACTED),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), REDACTED),
    (re.compile(r"\b(sk|pk|rk)_(live|test)_[A-Za-z0-9]{10,}"), REDACTED),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"), REDACTED),
    # Private keys.
    (
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
        REDACTED,
    ),
    # Passwords in URLs: scheme://user:password@host.
    (re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@]+:)[^\s@/]+@", re.IGNORECASE), rf"\1{REDACTED}@"),
)

# Words that mark a name as holding a credential.
_SENSITIVE_WORD = (
    r"(?:pass(?:word|wd)?|secret|token|api[-_]?key|apikey|credential|session|cookie|signature)"
)
_QUOTED = r""""(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'"""

# `"password": "abc"`, `api_key=abc` or `X-Api-Key: abc`, with a secret-looking name.
_SECRET_ASSIGNMENT = re.compile(
    r"""(?P<name>["']?[\w.-]*""" + _SENSITIVE_WORD + r"""[\w.-]*["']?\s*[:=]\s*)"""
    r"""(?P<value>\{\{[^{}]+\}\}|""" + _QUOTED + r"""|[^\s,&;"'}]+)""",
    re.IGNORECASE,
)

# Script calls such as `pm.environment.set('api_key', 'abc')`: a quoted secret name, then a value.
_SECRET_ARGUMENT = re.compile(
    r"""(?P<name>(?P<q>["'])[\w.-]*""" + _SENSITIVE_WORD + r"""[\w.-]*(?P=q)\s*,\s*)"""
    r"(?P<value>" + _QUOTED + ")",
    re.IGNORECASE,
)

# Long random-looking strings: 32+ characters of letters and digits mixed. UUIDs are kept.
_LONG_RANDOM = re.compile(r"(?<![\w/{-])[A-Za-z0-9+/_=-]{32,}(?![\w/}-])")
_UUID = re.compile(r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$", re.IGNORECASE)


def is_secret_name(name: str | None) -> bool:
    return bool(name) and bool(_SECRET_NAME.search(name or ""))


def is_placeholder(value: str) -> bool:
    return bool(_PLACEHOLDER.match(value))


def redact_text(text: str) -> str:
    """Remove anything in free text that looks like a credential."""
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    text = _SECRET_ASSIGNMENT.sub(_redact_assignment, text)
    text = _SECRET_ARGUMENT.sub(_redact_assignment, text)
    return _LONG_RANDOM.sub(_redact_long_random, text)


def redact_value(name: str | None, value: Any, *, secret: bool = False) -> str:
    """A field's value as safe text: hidden when the field is secret, unless it is a placeholder."""
    if value is None:
        return ""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    if is_placeholder(text):
        return text.strip()
    if secret or is_secret_name(name):
        return REDACTED if text else ""
    return redact_text(text)


def redact_json_text(text: str) -> str:
    """A JSON document with the values of secret fields hidden; other text is redacted as text."""
    try:
        document = json.loads(text)
    except ValueError:
        return redact_text(text)
    return json.dumps(_redact_json(document), indent=2, ensure_ascii=False)


def _redact_json(value: Any, name: str | None = None) -> Any:
    # Bodies are small after truncation, but nesting can still be deep: walk with a stack.
    root: list[Any] = [value]
    stack: list[tuple[Any, str | int, str | None]] = [(root, 0, name)]
    while stack:
        container, key, field_name = stack.pop()
        current = container[key]
        if isinstance(current, dict):
            for child_key in current:
                stack.append((current, child_key, str(child_key)))
        elif isinstance(current, list):
            for index in range(len(current)):
                stack.append((current, index, field_name))
        elif isinstance(current, str):
            container[key] = redact_value(field_name, current)
        elif current is not None and is_secret_name(field_name):
            container[key] = REDACTED
    return root[0]


def _redact_assignment(match: re.Match[str]) -> str:
    value = match.group("value")
    if is_placeholder(value.strip("\"'")):
        return match.group(0)
    quote = value[0] if value[:1] in ("'", '"') else ""
    return f"{match.group('name')}{quote}{REDACTED}{quote}"


def _redact_long_random(match: re.Match[str]) -> str:
    text = match.group(0)
    if _UUID.match(text):
        return text
    has_letter = any(character.isalpha() for character in text)
    has_digit = any(character.isdigit() for character in text)
    return REDACTED if has_letter and has_digit else text
