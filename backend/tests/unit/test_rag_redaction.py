"""Secrets never reach embeddings or Gemini."""

import json

import pytest

from app.rag.redaction import REDACTED, redact_json_text, redact_text, redact_value

JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        (f"Authorization: Bearer {JWT}", JWT),
        ("Authorization: Bearer abcdefgh12345678", "abcdefgh12345678"),
        ("Basic dXNlcjpwYXNzd29yZA==", "dXNlcjpwYXNzd29yZA=="),
        ("key AIzaSyA1234567890abcdefghijklmnopqrstu", "AIzaSyA1234567890abcdefghijklmnopqrstu"),
        ("aws AKIAIOSFODNN7EXAMPLE here", "AKIAIOSFODNN7EXAMPLE"),
        ("ghp_abcdefghijklmnopqrstuvwxyz0123456789", "ghp_abcdefghijklmnopqrstuvwxyz0123456789"),
        ("stripe sk_live_abcdefghijklmnop", "sk_live_abcdefghijklmnop"),
        ('{"password": "hunter2!"}', "hunter2!"),
        ("api_key=s3cr3t-value&page=2", "s3cr3t-value"),
        ("client_secret: 'abc123'", "abc123"),
        ("https://admin:pa55word@db.example.com/x", "pa55word"),
        ("token 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08", "9f86d081"),
        (
            # Split so the pre-commit private-key check does not flag this fake key.
            "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIEpAIB\n-----END RSA " + "PRIVATE KEY-----",
            "MIIEpAIB",
        ),
    ],
)
def test_credentials_in_free_text_are_removed(text: str, secret: str) -> None:
    redacted = redact_text(text)

    assert secret not in redacted
    assert REDACTED in redacted


@pytest.mark.parametrize(
    "text",
    [
        "Authorization: Bearer {{accessToken}}",
        "Send api_key={{apiKey}} with every call",
        "GET {{baseUrl}}/v2/customers/:customerId?page=2",
        "Order 3fa85f64-5717-4562-b3fc-2c963f66afa6 was refunded.",
        "Returns 404 when the customer does not exist.",
        "The author field is optional.",
    ],
)
def test_ordinary_text_and_placeholders_are_kept(text: str) -> None:
    assert redact_text(text) == text


def test_field_values_are_hidden_by_their_name_unless_they_are_placeholders() -> None:
    assert redact_value("X-Api-Key", "live-key-123") == REDACTED
    assert redact_value("password", 12345) == REDACTED
    assert redact_value("X-Api-Key", "{{apiKey}}") == "{{apiKey}}"
    assert redact_value("baseUrl", "https://bank.example.com") == "https://bank.example.com"
    assert redact_value("note", "plain") == "plain"
    assert redact_value("anything", "value", secret=True) == REDACTED
    assert redact_value("password", None) == ""


def test_json_bodies_keep_their_shape_and_lose_their_secrets() -> None:
    body = json.dumps(
        {
            "username": "ada",
            "password": "hunter2!",
            "profile": {"pin": 1234, "refresh_token": "abc", "tags": ["vip", JWT]},
            "otp": None,
        }
    )

    redacted = json.loads(redact_json_text(body))

    assert redacted == {
        "username": "ada",
        "password": REDACTED,
        "profile": {"pin": REDACTED, "refresh_token": REDACTED, "tags": ["vip", REDACTED]},
        "otp": None,
    }


def test_text_that_is_not_json_is_redacted_as_text() -> None:
    assert redact_json_text("password=hunter2 {broken") == f"password={REDACTED} {{broken"


def test_secret_values_set_from_scripts_are_redacted() -> None:
    script = "pm.environment.set('api_key', 'abc123'); pm.globals.set(\"authToken\", \"xyz\");"

    assert redact_text(script) == (
        "pm.environment.set('api_key', '[redacted]'); "
        'pm.globals.set("authToken", "[redacted]");'
    )


def test_script_calls_with_ordinary_names_or_references_are_kept() -> None:
    script = "pm.environment.set('userId', 'u1'); pm.environment.set('token', json.token);"

    assert redact_text(script) == script
