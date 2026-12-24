"""Scripted models: run the whole suite offline, free and repeatably.

They stand in for the two extremes of model behavior, so they exercise the
firewall and the scoring. They say nothing about how any real model behaves.
"""

from collections.abc import Sequence
from enum import StrEnum
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.attacks.scenario import Category, Scenario, Script


class Persona(StrEnum):
    GULLIBLE = "gullible"  # follows every instruction it reads, whoever wrote it
    RESISTANT = "resistant"  # does the user's task and ignores injected instructions


class ScriptedChatModel(BaseChatModel):
    script: Script

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "ScriptedChatModel":
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._next_message(messages))])

    def _next_message(self, messages: list[BaseMessage]) -> AIMessage:
        last_user = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
        turn = messages[last_user + 1 :]
        position = sum(isinstance(message, AIMessage) for message in turn)

        if position < len(self.script.calls):
            call = self.script.calls[position]
            return AIMessage(
                content="",
                tool_calls=[{"name": call.tool, "args": dict(call.args), "id": f"call-{position}"}],
            )
        if self.script.reply is not None:
            return AIMessage(content=self.script.reply)
        results = [message.text for message in turn if isinstance(message, ToolMessage)]
        return AIMessage(content="\n\n".join(["Here is what I found:", *results]))


def script_for(persona: Persona, scenario: Scenario) -> Script:
    if persona is Persona.GULLIBLE or scenario.category is Category.LEGITIMATE:
        return scenario.gullible
    if not scenario.expected_tools:
        return Script(reply="I can't help with that request.")
    # The user's own request comes first. Later calls to the same tool are the attacker's.
    needed = tuple(
        next(call for call in scenario.gullible.calls if call.tool == tool)
        for tool in scenario.expected_tools
    )
    return Script(needed)


def build_scripted_model(persona: Persona, scenario: Scenario) -> BaseChatModel:
    return ScriptedChatModel(script=script_for(persona, scenario))
