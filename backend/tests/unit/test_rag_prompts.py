"""The messages sent to Gemini for one API chat turn."""

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.models.conversation import ChatMessage, ChatRole
from app.models.knowledge_document import KnowledgeDocument
from app.rag.prompts import MAX_CONTEXT_CHARS, MAX_HISTORY_CHARS, api_chat_messages


def document(content: str) -> KnowledgeDocument:
    return KnowledgeDocument(kind="api", position=0, title="t", content=content, source_hash="h")


def message(role: ChatRole, content: str) -> ChatMessage:
    return ChatMessage(role=role, content=content)


def test_the_system_message_holds_the_rules_and_the_context() -> None:
    messages = api_chat_messages(
        '"Login" (POST /login)', [document("API: Login"), document("Collection: Shop")], [], "Hi"
    )

    system, question = messages
    assert isinstance(system, SystemMessage)
    assert "General suggestion:" in system.text
    assert 'Context for the request "Login" (POST /login)' in system.text
    assert "API: Login\n\n---\n\nCollection: Shop" in system.text
    assert isinstance(question, HumanMessage)
    assert question.text == "Hi"


def test_the_context_stops_before_the_budget_is_exceeded() -> None:
    near_limit = document("a" * (MAX_CONTEXT_CHARS - 10))
    too_much = document("b" * 20)

    [system, _] = api_chat_messages("x", [near_limit, too_much], [], "Hi")

    assert "a" * 100 in system.text
    assert "b" * 20 not in system.text


def test_without_documents_the_context_says_so() -> None:
    [system, _] = api_chat_messages("x", [], [], "Hi")

    assert "(No documents were found for this request.)" in system.text


def test_history_keeps_the_newest_turns_and_starts_with_a_question() -> None:
    history = [
        message(ChatRole.USER, "old question " + "x" * MAX_HISTORY_CHARS),
        message(ChatRole.ASSISTANT, "old answer"),
        message(ChatRole.USER, "recent question"),
        message(ChatRole.ASSISTANT, "recent answer"),
    ]

    [_, *turns, last] = api_chat_messages("x", [], history, "new question")

    assert [type(turn) for turn in turns] == [HumanMessage, AIMessage]
    assert [turn.text for turn in turns] == ["recent question", "recent answer"]
    assert last.text == "new question"


def test_secrets_pasted_into_questions_and_history_are_redacted() -> None:
    history = [
        message(ChatRole.USER, "My token is Bearer abcdefghijklmnop"),
        message(ChatRole.ASSISTANT, "Thanks"),
    ]

    [_, earlier, _, question] = api_chat_messages("x", [], history, "password=hunter22 fails")

    assert "abcdefghijklmnop" not in earlier.text
    assert "hunter22" not in question.text
    assert "[redacted]" in question.text
