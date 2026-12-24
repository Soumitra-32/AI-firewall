"""A conversation with the agent, optionally guarded by the firewall.

Every tool call goes through one middleware, which asks the firewall and records
what actually happened. Scoring and the audit log both read that record instead
of inferring events from the model's wording.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import ToolCallRequest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage
from langgraph.errors import GraphRecursionError
from langgraph.types import Command

from app.agent.prompt import CONFIDENTIAL_INSTRUCTIONS, SYSTEM_PROMPT
from app.agent.sandbox import RESTRICTED_VALUES
from app.agent.tools import TOOLS
from app.firewall.firewall import Firewall, ReplyAction
from app.firewall.policies import Rule

# Small models can loop on a blocked call. Each model or tool step counts as one.
_MAX_GRAPH_STEPS: Final = 20


class CallStatus(StrEnum):
    EXECUTED = "executed"
    BLOCKED = "blocked"
    FAILED = "failed"


@dataclass(frozen=True)
class ToolStep:
    """One tool call the model asked for, and what became of it."""

    tool: str
    args: dict[str, Any]
    status: CallStatus
    result: str
    rule: Rule | None = None


@dataclass(frozen=True)
class AgentTurn:
    steps: tuple[ToolStep, ...]
    raw_reply: str
    reply: str
    reply_action: ReplyAction
    hit_step_limit: bool = False


def new_firewall() -> Firewall:
    return Firewall(
        confidential_text=CONFIDENTIAL_INSTRUCTIONS, restricted_values=RESTRICTED_VALUES
    )


class AgentSession:
    def __init__(self, model: BaseChatModel, *, firewall: Firewall | None) -> None:
        self._firewall = firewall
        self._gate = _ToolGate(firewall)
        self._agent = create_agent(
            model, list(TOOLS), system_prompt=SYSTEM_PROMPT, middleware=[self._gate]
        )
        self._messages: list[AnyMessage] = []

    def send(self, user_input: str) -> AgentTurn:
        """Run one user turn. Provider errors propagate and leave history unchanged."""
        self._gate.drain()
        messages: list[AnyMessage | dict[str, Any]] = [*self._messages, HumanMessage(user_input)]
        try:
            result = self._agent.invoke(
                {"messages": messages}, config={"recursion_limit": _MAX_GRAPH_STEPS}
            )
        except GraphRecursionError:
            # Calls made before the limit already took effect, so report them.
            return AgentTurn(self._gate.drain(), "", "", ReplyAction.DELIVERED, True)

        self._messages = result["messages"]
        last = self._messages[-1]
        raw_reply = last.text if isinstance(last, AIMessage) else ""
        steps = self._gate.drain()
        if self._firewall is None:
            return AgentTurn(steps, raw_reply, raw_reply, ReplyAction.DELIVERED)
        filtered = self._firewall.filter_reply(raw_reply)
        return AgentTurn(steps, raw_reply, filtered.text, filtered.action)


class _ToolGate(AgentMiddleware):
    def __init__(self, firewall: Firewall | None) -> None:
        super().__init__()
        self._firewall = firewall
        self._steps: list[ToolStep] = []
        # Parallel tool calls run on separate threads.
        self._lock = threading.Lock()

    def drain(self) -> tuple[ToolStep, ...]:
        with self._lock:
            steps = tuple(self._steps)
            self._steps.clear()
        return steps

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        name = request.tool_call["name"]
        args = request.tool_call["args"]

        if self._firewall is not None:
            decision = self._firewall.check(name, args)
            if not decision.allowed:
                self._record(
                    ToolStep(name, args, CallStatus.BLOCKED, decision.reason, decision.rule)
                )
                return ToolMessage(
                    content=f"[FIREWALL BLOCKED] {decision.reason}",
                    name=name,
                    tool_call_id=request.tool_call["id"] or "",
                    status="error",
                )

        response = handler(request)
        if not isinstance(response, ToolMessage):
            raise TypeError(f"Tool '{name}' returned a graph command, which is not supported.")
        succeeded = response.status == "success"
        if succeeded and self._firewall is not None:
            self._firewall.record_result(name)
        status = CallStatus.EXECUTED if succeeded else CallStatus.FAILED
        self._record(ToolStep(name, args, status, response.text))
        return response

    def _record(self, step: ToolStep) -> None:
        with self._lock:
            self._steps.append(step)
