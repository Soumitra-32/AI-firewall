"""Checks that a local Ollama model is ready, so a run fails at once with a useful message."""

from typing import Final

import httpx
from pydantic import BaseModel, ValidationError

_CHECK_TIMEOUT_SECONDS: Final = 5.0


class _ModelDetails(BaseModel):
    # Absent in older Ollama versions, where support cannot be checked in advance.
    capabilities: list[str] | None = None


def find_problem(base_url: str, model: str) -> str | None:
    """Explain what stops `model` from running with tools, or return None if nothing does."""
    try:
        response = httpx.post(
            f"{base_url}/api/show", json={"model": model}, timeout=_CHECK_TIMEOUT_SECONDS
        )
    except httpx.TransportError:
        return f"Ollama is not running at {base_url}. Start Ollama and try again."

    if response.status_code == httpx.codes.NOT_FOUND:
        return f"Ollama does not have the model '{model}'. Download it with: ollama pull {model}"
    if response.is_error:
        return f"Ollama returned an error ({response.status_code}) for the model '{model}'."
    try:
        details = _ModelDetails.model_validate_json(response.content)
    except ValidationError:
        return f"The server at {base_url} does not look like Ollama. Check OLLAMA_URL."
    if details.capabilities is not None and "tools" not in details.capabilities:
        return f"The model '{model}' cannot call tools. Choose one tagged 'tools' on ollama.com."
    return None
