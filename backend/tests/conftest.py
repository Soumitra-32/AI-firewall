import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import SecretStr

from app.config import Provider, Settings, get_settings
from app.database.database import Database
from app.database.models import Base
from app.database.store import RunStore


@pytest.fixture(autouse=True)
def _isolated_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Never let a test read the developer's .env, keys or database."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def settings(tmp_path: Path) -> Iterator[Settings]:
    # CI also runs the suite on Postgres. Its tables are dropped after every test.
    postgres_url = os.environ.get("TEST_DATABASE_URL")
    url = postgres_url or f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    yield Settings(
        llm_provider=Provider.SCRIPTED,
        database_url=SecretStr(url),
    )
    if postgres_url:
        database = Database(postgres_url)
        with database.transaction() as session:
            Base.metadata.drop_all(session.connection())
        database.dispose()


@pytest.fixture
def store(settings: Settings) -> Iterator[RunStore]:
    database = Database(settings.database_url.get_secret_value())
    database.create_schema()
    yield RunStore(database)
    database.dispose()
