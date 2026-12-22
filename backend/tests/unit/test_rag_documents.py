"""Knowledge documents: what they say about a request, and what they never contain."""

from typing import Any

from app.postman.request_view import describe_request
from app.rag.documents import (
    CHUNK_CHARS,
    DocumentKind,
    PreparedDocument,
    RequestVersionInfo,
    api_documents,
    collection_documents,
    folder_documents,
    source_hash,
)

JsonObject = dict[str, Any]

# Planted secrets: none of them may appear in any document.
SECRETS = (
    "collection-bearer-token-123",
    "folder-api-key-456",
    "header-session-789",
    "body-password-abc",
    "example-refresh-token-def",
    "secret-variable-value",
    "script-api-key-xyz",
)

COLLECTION: JsonObject = {
    "info": {
        "name": "Bank API",
        "description": "Accounts and payments. Log in first to get a token.",
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "auth": {
        "type": "bearer",
        "bearer": [{"key": "token", "value": "collection-bearer-token-123", "type": "string"}],
    },
    "variable": [
        {"key": "baseUrl", "value": "https://bank.example.com"},
        {"key": "clientSecret", "value": "secret-variable-value"},
        {"key": "region", "value": "secret-variable-value", "type": "secret"},
    ],
    "event": [
        {
            "listen": "prerequest",
            "script": {"exec": ["pm.request.headers.add({key: 'x', value: 'y'});"]},
        }
    ],
}

FOLDER: JsonObject = {
    "name": "Payments",
    "description": "Moving money between accounts.",
    "auth": {
        "type": "apikey",
        "apikey": [
            {"key": "key", "value": "X-Api-Key"},
            {"key": "value", "value": "folder-api-key-456"},
        ],
    },
}

REQUEST: JsonObject = {
    "name": "Create a payment",
    "request": {
        "method": "POST",
        "header": [
            {"key": "Content-Type", "value": "application/json"},
            {"key": "X-Session", "value": "header-session-789"},
        ],
        "url": {
            "raw": "{{baseUrl}}/v2/payments?notify=true",
            "host": ["{{baseUrl}}"],
            "path": ["v2", "payments"],
            "query": [{"key": "notify", "value": "true", "description": "Optional. Email me"}],
        },
        "body": {
            "mode": "raw",
            "raw": '{"amount": 10, "currency": "GBP", "password": "body-password-abc"}',
            "options": {"raw": {"language": "json"}},
        },
        "description": "Required fields: amount and currency. " + "Long detail. " * 80,
    },
    "event": [
        {
            "listen": "test",
            "script": {"exec": ["pm.environment.set('api_key', 'script-api-key-xyz');"]},
        }
    ],
    "response": [
        {
            "name": "Created",
            "code": 201,
            "status": "Created",
            "header": [{"key": "Content-Type", "value": "application/json"}],
            "body": '{"id": "pay_1", "refresh_token": "example-refresh-token-def"}',
        }
    ],
}

V2 = RequestVersionInfo(value="v2", assigned=False, source="url")


def request_documents() -> list[PreparedDocument]:
    view = describe_request(COLLECTION, [FOLDER], REQUEST)
    return api_documents(view, ["Payments"], V2)


def every_document() -> list[PreparedDocument]:
    return [
        *collection_documents(COLLECTION),
        *folder_documents(FOLDER, ["Payments"]),
        *request_documents(),
    ]


def test_no_planted_secret_appears_in_any_document() -> None:
    for document in every_document():
        for secret in SECRETS:
            assert secret not in document.content, (secret, document.title)
            assert secret not in document.title


def test_the_primary_document_describes_the_request_and_what_it_inherits() -> None:
    primary, *details = request_documents()

    assert primary.kind == DocumentKind.API
    assert primary.title == "API: Create a payment"
    content = primary.content
    assert "Request: POST {{baseUrl}}/v2/payments?notify=true" in content
    assert "Path: /v2/payments" in content
    assert "Folder: Payments" in content
    assert "Version: v2 (detected from the URL path)" in content
    assert 'Auth: apikey, inherited from folder "Payments".' in content
    assert "- notify = true (optional): Optional. Email me" in content
    assert "- X-Session = [redacted]" in content
    assert '"currency": "GBP"' in content
    assert "- Created: 201 Created" in content
    assert all(detail.kind == DocumentKind.API_DETAIL for detail in details)


def test_long_descriptions_scripts_and_examples_become_detail_documents() -> None:
    _, *details = request_documents()
    titles = [detail.title for detail in details]

    assert "API: Create a payment: description, continued" in titles
    assert "API: Create a payment: pre-request script" in titles  # inherited from the collection
    assert "API: Create a payment: test script" in titles
    assert "API: Create a payment: example response Created" in titles
    assert all(len(detail.content) <= CHUNK_CHARS + 200 for detail in details)


def test_collection_and_folder_documents_cover_shared_settings() -> None:
    [collection, *_] = collection_documents(COLLECTION)
    [folder] = folder_documents(FOLDER, ["Payments"])

    assert "Log in first to get a token." in collection.content
    assert "Auth for the whole collection: bearer." in collection.content
    assert "- baseUrl = https://bank.example.com" in collection.content
    assert "- clientSecret = [redacted]" in collection.content
    assert "- region = [redacted]" in collection.content
    assert folder.title == "Folder: Payments"
    assert "Auth for requests in this folder: apikey." in folder.content


def test_the_source_hash_changes_only_when_the_source_changes() -> None:
    renamed = {**REQUEST, "name": "Make a payment"}

    assert source_hash(REQUEST, "v2") == source_hash(dict(REQUEST), "v2")
    assert source_hash(REQUEST, "v2") != source_hash(renamed, "v2")
    assert source_hash(REQUEST, "v2") != source_hash(REQUEST, "v3")
