import pytest

from app.core.request_id import resolve_request_id


def test_well_formed_incoming_request_id_is_reused() -> None:
    assert resolve_request_id("abc-123_DEF.4") == "abc-123_DEF.4"


@pytest.mark.parametrize(
    "incoming",
    [None, "", "has spaces", "line\nbreak", "x" * 65, '{"json": true}'],
)
def test_missing_or_unsafe_request_id_is_replaced(incoming: str | None) -> None:
    request_id = resolve_request_id(incoming)

    assert request_id != incoming
    assert len(request_id) == 32
