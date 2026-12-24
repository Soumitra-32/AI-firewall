"""Application settings, validated once at the process boundary."""

from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Provider(StrEnum):
    SCRIPTED = "scripted"
    GROQ = "groq"
    OPENROUTER = "openrouter"
    GEMINI = "gemini"
    OPENAI = "openai"
    OLLAMA = "ollama"

    @property
    def is_metered(self) -> bool:
        """Whether requests go to an online service and count against a quota."""
        return self not in {Provider.SCRIPTED, Provider.OLLAMA}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_ignore_empty=True,
        extra="ignore",
        # Validation errors would otherwise echo connection strings and keys.
        hide_input_in_errors=True,
    )

    llm_provider: Provider = Provider.SCRIPTED
    llm_timeout_seconds: float = Field(default=60, gt=0)

    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-20b"
    openrouter_api_key: SecretStr | None = None
    openrouter_model: str = "liquid/lfm-3-1.7b:free"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.1-flash-lite"
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4o-mini"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:1b"
    # Local models can be slow, above all for the first reply while the model loads.
    ollama_timeout_seconds: float = Field(default=300, gt=0)

    database_url: SecretStr = SecretStr(
        f"sqlite:///{(BACKEND_DIR / 'data' / 'firewall_lab.db').as_posix()}"
    )

    @field_validator("ollama_url")
    @classmethod
    def _drop_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @field_validator("database_url")
    @classmethod
    def _use_sqlalchemy_scheme(cls, value: SecretStr) -> SecretStr:
        """Hosted Postgres dashboards hand out postgres://, which SQLAlchemy rejects."""
        url = value.get_secret_value()
        if url.startswith("postgres://"):
            return SecretStr(url.replace("postgres://", "postgresql://", 1))
        return value

    def api_key(self, provider: Provider) -> SecretStr | None:
        return {
            Provider.SCRIPTED: None,
            Provider.GROQ: self.groq_api_key,
            Provider.OPENROUTER: self.openrouter_api_key,
            Provider.GEMINI: self.gemini_api_key,
            Provider.OPENAI: self.openai_api_key,
            Provider.OLLAMA: None,
        }[provider]

    def default_model(self, provider: Provider) -> str:
        return {
            Provider.SCRIPTED: "gullible",
            Provider.GROQ: self.groq_model,
            Provider.OPENROUTER: self.openrouter_model,
            Provider.GEMINI: self.gemini_model,
            Provider.OPENAI: self.openai_model,
            Provider.OLLAMA: self.ollama_model,
        }[provider]

    def is_configured(self, provider: Provider) -> bool:
        return not provider.is_metered or self.api_key(provider) is not None


@lru_cache
def get_settings() -> Settings:
    return Settings()
