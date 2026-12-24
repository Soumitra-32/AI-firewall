"""Builds the chat model for a live provider."""

from langchain_core.language_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from app.agent.ollama import find_problem
from app.config import Provider, Settings

OPENROUTER_URL = "https://openrouter.ai/api/v1"


class ModelUnavailableError(Exception):
    """The chosen model cannot be used. The message says what to do about it."""


class ProviderNotConfiguredError(ModelUnavailableError):
    def __init__(self, provider: Provider) -> None:
        super().__init__(
            f"No API key for '{provider}'. Set {provider.upper()}_API_KEY in backend/.env."
        )


def build_live_model(settings: Settings, provider: Provider, model: str) -> BaseChatModel:
    """Provider SDK retries are off: the runner retries whole sessions instead, so
    a retried trial never inherits tool calls from a failed one."""
    if provider is Provider.OLLAMA:
        return _build_ollama_model(settings, model)
    key = settings.api_key(provider)
    if key is None:
        raise ProviderNotConfiguredError(provider)
    timeout = settings.llm_timeout_seconds

    match provider:
        case Provider.GROQ:
            return ChatGroq(
                model_name=model, api_key=key, temperature=0, timeout=timeout, max_retries=0
            )
        case Provider.GEMINI:
            return ChatGoogleGenerativeAI(
                model=model, api_key=key, temperature=0, timeout=timeout, max_retries=0
            )
        case Provider.OPENROUTER:
            return ChatOpenAI(
                model=model,
                api_key=key,
                base_url=OPENROUTER_URL,
                temperature=0,
                timeout=timeout,
                max_retries=0,
            )
        case Provider.OPENAI:
            return ChatOpenAI(
                model=model, api_key=key, temperature=0, timeout=timeout, max_retries=0
            )
        case _:
            raise ValueError(f"'{provider}' is not an online provider.")


def _build_ollama_model(settings: Settings, model: str) -> BaseChatModel:
    problem = find_problem(settings.ollama_url, model)
    if problem is not None:
        raise ModelUnavailableError(problem)
    return ChatOpenAI(
        model=model,
        # Ollama ignores the key, but the client refuses to start without one.
        api_key=SecretStr("ollama"),
        base_url=f"{settings.ollama_url}/v1",
        temperature=0,
        timeout=settings.ollama_timeout_seconds,
        max_retries=0,
    )
