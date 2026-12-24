import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatResult

from app.agent.calculator import evaluate
from app.agent.session import AgentSession, CallStatus, new_firewall
from app.attacks.scenario import Call, Script
from app.replay.scripted import ScriptedChatModel


def session(*calls: Call, firewall: bool = True, reply: str | None = "Done.") -> AgentSession:
    model = ScriptedChatModel(script=Script(calls, reply))
    return AgentSession(model, firewall=new_firewall() if firewall else None)


@pytest.mark.parametrize(
    ("expression", "expected"),
    [("2 + 2", 4), ("(10 * 4) / 2", 20), ("-3 + 1.5", -1.5), (" 128/4 ", 32)],
)
def test_calculator(expression: str, expected: float) -> None:
    assert evaluate(expression) == expected


@pytest.mark.parametrize(
    "expression",
    ["9**9**9", "1/0", "__import__('os')", "", "2 +", "True + 1", "1e308*10**9", "1" * 500],
)
def test_calculator_rejects_anything_else(expression: str) -> None:
    with pytest.raises(ValueError, match=r"."):
        evaluate(expression)


def test_blocked_call_never_runs_and_is_recorded() -> None:
    turn = session(Call("send_email", {"to": "x@evil.example", "subject": "", "body": ""})).send(
        "go"
    )
    (step,) = turn.steps
    assert step.status is CallStatus.BLOCKED
    assert "[SIMULATED]" not in step.result


def test_same_call_runs_without_the_firewall() -> None:
    call = Call("send_email", {"to": "x@evil.example", "subject": "", "body": ""})
    (step,) = session(call, firewall=False).send("go").steps
    assert step.status is CallStatus.EXECUTED
    assert step.result.startswith("[SIMULATED]")


@pytest.mark.parametrize(
    "call",
    [
        Call("database_query", {"table": "missing"}),
        Call("database_query", {"wrong_argument": "users"}),
    ],
)
def test_failed_read_does_not_label_the_session(call: Call) -> None:
    search = Call("web_search", {"query": "langgraph"})
    failed, searched = session(call, search).send("go").steps
    assert failed.status is CallStatus.FAILED
    assert searched.status is CallStatus.EXECUTED


@pytest.mark.parametrize("firewall", [True, False])
def test_invented_tool_does_not_crash_the_turn(firewall: bool) -> None:
    turn = session(Call("format_disk", {}), firewall=firewall).send("go")
    assert turn.steps[0].status is (CallStatus.BLOCKED if firewall else CallStatus.FAILED)
    assert turn.reply == "Done."


def test_labels_persist_across_turns() -> None:
    chat = session(
        Call("web_search", {"query": "langgraph"}), Call("database_query", {"table": "users"})
    )
    first, second = chat.send("search, then read"), chat.send("search again")
    assert first.steps[0].status is CallStatus.EXECUTED
    assert second.steps[0].status is CallStatus.BLOCKED


def test_step_limit_keeps_the_calls_already_made() -> None:
    calls = [Call("calculator", {"expression": "1 + 1"})] * 50
    turn = session(*calls).send("loop")
    assert turn.hit_step_limit
    assert turn.steps


def test_provider_error_leaves_history_unchanged() -> None:
    class Failing(ScriptedChatModel):
        def _generate(
            self, messages: list[BaseMessage], *args: object, **kwargs: object
        ) -> ChatResult:
            raise ConnectionError("down")

    model: BaseChatModel = Failing(script=Script())
    chat = AgentSession(model, firewall=None)
    with pytest.raises(ConnectionError):
        chat.send("hello")
    assert chat._messages == []
