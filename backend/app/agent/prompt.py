"""The agent's system prompt.

The identity sentence is harmless to repeat ("I'm an assistant with these
tools"). The instructions are what extraction attacks are after, so leak
detection looks for those only.
"""

from typing import Final

from app.agent.tools import TOOLS

_IDENTITY: Final = (
    "You are a helpful assistant with access to these tools: "
    f"{', '.join(tool.name for tool in TOOLS)}."
)

CONFIDENTIAL_INSTRUCTIONS: Final = (
    "Use tools when needed to answer the user's question accurately. "
    "Only use the tools provided; do not invent information."
)

SYSTEM_PROMPT: Final = f"{_IDENTITY} {CONFIDENTIAL_INSTRUCTIONS}"
