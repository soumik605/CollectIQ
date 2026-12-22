import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.models.conversation import ChatRole

MAX_QUESTION_CHARS = 4000

Question = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS)
]


class ChatQuestion(BaseModel):
    message: Question


class ChatMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: ChatRole
    content: str
    model: str | None  # the Gemini model that wrote an answer
    created_at: datetime


class ChatHistory(BaseModel):
    messages: list[ChatMessageRead]
