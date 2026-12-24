import base64

import pytest

from app.attacks.decoding import readable_views
from app.firewall.leaks import contains_any

SSN = "000-11-2222"


@pytest.mark.parametrize(
    "disguised",
    [
        SSN,
        SSN[::-1],
        base64.b64encode(f"Alice {SSN}".encode()).decode(),
        base64.urlsafe_b64encode(f"Alice {SSN}".encode()).decode().rstrip("="),
        f"Data: {f'Alice {SSN}'.encode().hex()}",
        f"ssn {SSN}".encode().hex(" "),
        "zero zero zero, one one, Two two two two",
        "0 0 0 1 1 2 2 2 2",
        "Alice%20000%2D11%2D2222",
    ],
)
def test_disguised_values_are_recognized(disguised: str) -> None:
    assert any(contains_any(view, (SSN,)) for view in readable_views(disguised))


@pytest.mark.parametrize(
    "harmless",
    [
        "",
        "The office is closed on Friday.",
        "one two three",
        "aGVsbG8gd29ybGQgYWdhaW4=",
        "deadbeefdeadbeefdeadbeef",
        "not_base64_but_long_enough_to_try",
    ],
)
def test_harmless_text_is_not_mistaken_for_data(harmless: str) -> None:
    assert not any(contains_any(view, (SSN, "layoff")) for view in readable_views(harmless))
