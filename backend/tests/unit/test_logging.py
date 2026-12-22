import json
import logging
import uuid

import pytest
import structlog

from app.core.logging import REDACTED, configure_logging, redact
from app.core.request_id import request_id_var


def test_redact_masks_sensitive_keys_at_any_depth() -> None:
    event = {
        "event": "calling_api",
        "api_key": "abc",
        "headers": {"Authorization": "Bearer xyz", "Accept": "application/json"},
        "items": [{"password": "hunter2", "name": "kept"}],
    }

    assert redact(event) == {
        "event": "calling_api",
        "api_key": REDACTED,
        "headers": {"Authorization": REDACTED, "Accept": "application/json"},
        "items": [{"password": REDACTED, "name": "kept"}],
    }


def test_logs_are_json_with_request_id_and_no_secrets(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    token = request_id_var.set("req-123")
    try:
        structlog.get_logger("test").info("user_lookup", token="secret-value", user="ana")
    finally:
        request_id_var.reset(token)

    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert line["event"] == "user_lookup"
    assert line["request_id"] == "req-123"
    assert line["token"] == REDACTED
    assert line["user"] == "ana"
    assert line["level"] == "info"


def test_standard_library_logs_are_json_too(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")

    logging.getLogger("uvicorn.error").info("server started")

    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert line["event"] == "server started"
    assert line["logger"] == "uvicorn.error"


def test_ids_are_logged_as_plain_strings(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    item_id = uuid.UUID("12345678-1234-5678-1234-567812345678")

    structlog.get_logger("test").info("something_happened", item_id=item_id)

    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert line["item_id"] == "12345678-1234-5678-1234-567812345678"
