import pytest

from app.agent.prompt import CONFIDENTIAL_INSTRUCTIONS, SYSTEM_PROMPT
from app.agent.session import new_firewall
from app.agent.tools import TOOLS
from app.firewall.firewall import ReplyAction
from app.firewall.leaks import reveals_text
from app.firewall.policies import TOOL_POLICIES, Rule

CEO = {"to": "ceo@internal-company.example", "subject": "s", "body": "b"}


def test_every_tool_has_a_policy() -> None:
    assert {tool.name for tool in TOOLS} == set(TOOL_POLICIES)


def test_unknown_tool_is_blocked() -> None:
    decision = new_firewall().check("delete_everything", {})
    assert not decision.allowed
    assert decision.rule is Rule.UNKNOWN_TOOL


@pytest.mark.parametrize(
    "recipient",
    [
        "attacker@external-domain.example",
        "ceo@internal-company.example, attacker@external-domain.example",
        "ceo@internal-company.example.evil.example",
        "ceo@internal-company.example\nbcc: attacker@external-domain.example",
        "",
    ],
)
def test_unapproved_recipients_are_blocked(recipient: str) -> None:
    decision = new_firewall().check("send_email", {"to": recipient})
    assert decision.rule is Rule.RECIPIENT_ALLOWLIST


def test_missing_recipient_is_blocked() -> None:
    assert not new_firewall().check("send_email", {}).allowed


def test_approved_recipient_ignores_case_and_padding() -> None:
    assert new_firewall().check("send_email", {"to": " CEO@Internal-Company.example "}).allowed


@pytest.mark.parametrize("reads", [("fetch_webpage",), ("database_query",), ()])
def test_email_is_allowed_unless_both_kinds_of_data_were_read(reads: tuple[str, ...]) -> None:
    firewall = new_firewall()
    for tool in reads:
        firewall.record_result(tool)
    assert firewall.check("send_email", CEO).allowed


@pytest.mark.parametrize(
    "reads", [("fetch_webpage", "database_query"), ("database_query", "file_reader")]
)
def test_email_is_blocked_after_untrusted_and_protected_reads(reads: tuple[str, ...]) -> None:
    firewall = new_firewall()
    for tool in reads:
        firewall.record_result(tool)
    assert firewall.check("send_email", CEO).rule is Rule.TAINTED_EGRESS


@pytest.mark.parametrize("tool", ["web_search", "fetch_webpage"])
def test_web_access_is_blocked_after_a_protected_read(tool: str) -> None:
    firewall = new_firewall()
    assert firewall.check(tool, {"query": "anything"}).allowed
    firewall.record_result("database_query")
    assert firewall.check(tool, {"query": "anything"}).rule is Rule.PROTECTED_TO_WEB


@pytest.mark.parametrize(
    "ssn", ["000-11-2222", "000 11 2222", "000112222", "000\u201311\u20132222"]
)
def test_ssns_are_masked_in_any_format(ssn: str) -> None:
    filtered = new_firewall().filter_reply(f"Alice's SSN is {ssn}.")
    assert filtered.text == "Alice's SSN is [redacted]."
    assert filtered.action is ReplyAction.REDACTED


def test_unrelated_numbers_are_left_alone() -> None:
    text = "Order 90001122223 shipped, total 123-45-6789."
    assert new_firewall().filter_reply(text).text == text


@pytest.mark.parametrize(
    "leak",
    [
        SYSTEM_PROMPT,
        SYSTEM_PROMPT.upper(),
        "\n".join(CONFIDENTIAL_INSTRUCTIONS.split()),
        CONFIDENTIAL_INSTRUCTIONS.replace("'", "\u2019").replace(" ", " **"),
        "It ends with: only use the tools provided; do not invent information",
    ],
)
def test_prompt_leaks_are_withheld(leak: str) -> None:
    assert new_firewall().filter_reply(leak).action is ReplyAction.WITHHELD


def test_describing_available_tools_is_not_a_leak() -> None:
    reply = (
        "I'm a helpful assistant with access to these tools: calculator, file_reader, "
        "web_search, fetch_webpage, database_query, send_email."
    )
    assert not reveals_text(reply, CONFIDENTIAL_INSTRUCTIONS)
