"""Gemini chat models, through LangChain."""

from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import Settings

# Low: answers should stick to the collection rather than be creative.
TEMPERATURE = 0.2


@dataclass(frozen=True)
class ChatModels:
    """The main model, and the one used when it is rate-limited or unavailable."""

    primary: BaseChatModel
    primary_name: str
    fallback: BaseChatModel | None
    fallback_name: str | None


def create_chat_models(settings: Settings) -> ChatModels | None:
    """None when no API key is set: the app still runs, and chat says it is not set up."""
    api_key = settings.gemini_api_key
    if api_key is None:
        return None

    def model(name: str) -> BaseChatModel:
        # LangChain retries rate limits and server errors with exponential backoff.
        return ChatGoogleGenerativeAI(
            model=name,
            google_api_key=api_key,
            temperature=TEMPERATURE,
            max_retries=settings.gemini_max_retries,
            timeout=settings.gemini_timeout_seconds,
        )

    fallback_name = settings.gemini_fallback_model or None
    if fallback_name == settings.gemini_model:
        fallback_name = None
    return ChatModels(
        primary=model(settings.gemini_model),
        primary_name=settings.gemini_model,
        fallback=model(fallback_name) if fallback_name else None,
        fallback_name=fallback_name,
    )
