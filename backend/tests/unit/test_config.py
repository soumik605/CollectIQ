import pytest

from app.core.config import Settings

DATABASE_URL = "postgresql+asyncpg://user:pass@localhost:5432/db"


def make_settings(monkeypatch: pytest.MonkeyPatch, **env: str) -> Settings:
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return Settings(_env_file=None)  # ignore the developer's .env file


def test_blank_gemini_api_key_is_treated_as_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = make_settings(monkeypatch, GEMINI_API_KEY="  ")

    assert settings.gemini_api_key is None


def test_gemini_api_key_is_hidden_when_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = make_settings(monkeypatch, GEMINI_API_KEY="real-key")

    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == "real-key"
    assert "real-key" not in repr(settings)


def test_database_password_is_hidden_when_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = make_settings(monkeypatch)

    assert "pass@" not in repr(settings)


def test_cors_origins_are_read_as_a_comma_separated_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = make_settings(
        monkeypatch, CORS_ORIGINS="http://localhost:4200, http://127.0.0.1:4200,"
    )

    assert settings.cors_origins == ["http://localhost:4200", "http://127.0.0.1:4200"]


def test_defaults_cover_llm_and_upload_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = make_settings(monkeypatch)

    assert settings.gemini_model == "gemini-3.8-flash"
    assert settings.gemini_fallback_model == "gemini-3.5-flash-lite"
    assert settings.max_upload_size_bytes == 50 * 1024 * 1024


def test_upload_size_must_be_positive(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="greater than 0"):
        make_settings(monkeypatch, MAX_UPLOAD_SIZE_MB="0")
