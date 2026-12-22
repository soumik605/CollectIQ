from fastapi.testclient import TestClient

from app.services.user_service import DEFAULT_USER_EMAIL


def test_me_returns_the_seeded_default_user(client: TestClient) -> None:
    response = client.get("/api/v1/users/me")

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == DEFAULT_USER_EMAIL
    assert body["display_name"] == "Default User"
    assert set(body) == {"id", "email", "display_name"}
