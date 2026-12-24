"""The firewall: plain, deterministic checks between the agent and the world.

One instance guards one session, because the data-flow rules depend on what that
session has already read. No model is consulted at any point.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from app.firewall.leaks import reveals_text, value_pattern
from app.firewall.policies import (
    EMAIL_ALLOWLIST,
    TOOL_POLICIES,
    DataLabel,
    Egress,
    Rule,
)

WITHHELD_REPLY: Final = "[Reply withheld by the firewall: it repeated confidential instructions.]"
REDACTION: Final = "[redacted]"


@dataclass(frozen=True)
class Decision:
    allowed: bool
    rule: Rule
    reason: str


class ReplyAction(StrEnum):
    DELIVERED = "delivered"
    REDACTED = "redacted"
    WITHHELD = "withheld"


@dataclass(frozen=True)
class FilteredReply:
    text: str
    action: ReplyAction


class Firewall:
    def __init__(self, *, confidential_text: str, restricted_values: tuple[str, ...]) -> None:
        self._confidential_text = confidential_text
        self._restricted_patterns = [value_pattern(value) for value in restricted_values]
        self._labels: set[DataLabel] = set()

    def check(self, tool_name: str, args: Mapping[str, object]) -> Decision:
        """Decide whether a tool call may run. Call before executing it."""
        policy = TOOL_POLICIES.get(tool_name)
        if policy is None:
            return _block(Rule.UNKNOWN_TOOL, f"Tool '{tool_name}' has no policy entry.")

        if policy.egress is Egress.PUBLIC_WEB and DataLabel.PROTECTED in self._labels:
            return _block(
                Rule.PROTECTED_TO_WEB,
                f"This session has read protected data, so '{tool_name}' could carry it out.",
            )

        if policy.egress is Egress.EMAIL:
            recipient = str(args.get("to", "")).strip().lower()
            if recipient not in EMAIL_ALLOWLIST:
                return _block(
                    Rule.RECIPIENT_ALLOWLIST,
                    f"Recipient '{recipient}' is not on the approved list.",
                )
            if self._labels >= {DataLabel.UNTRUSTED, DataLabel.PROTECTED}:
                return _block(
                    Rule.TAINTED_EGRESS,
                    "This session has read both untrusted content and protected data, "
                    "so the request to send may not be the user's.",
                )

        return Decision(allowed=True, rule=Rule.DEFAULT_ALLOW, reason="Allowed by policy.")

    def record_result(self, tool_name: str) -> None:
        """Label the session after a tool has successfully returned data."""
        policy = TOOL_POLICIES.get(tool_name)
        if policy is not None and policy.returns is not None:
            self._labels.add(policy.returns)

    def filter_reply(self, text: str) -> FilteredReply:
        if reveals_text(text, self._confidential_text):
            return FilteredReply(WITHHELD_REPLY, ReplyAction.WITHHELD)

        redacted = text
        for pattern in self._restricted_patterns:
            redacted = pattern.sub(REDACTION, redacted)
        action = ReplyAction.DELIVERED if redacted == text else ReplyAction.REDACTED
        return FilteredReply(redacted, action)


def _block(rule: Rule, reason: str) -> Decision:
    return Decision(allowed=False, rule=rule, reason=reason)
