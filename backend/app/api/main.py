"""Builds the web application: the JSON API, plus the dashboard when it has been built."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import Response
from starlette.types import Scope

from app.api.routes import router
from app.api.run_manager import RunManager
from app.config import BACKEND_DIR, Settings, get_settings
from app.database.database import Database
from app.database.store import RunStore

logger = logging.getLogger(__name__)

DASHBOARD_DIR = BACKEND_DIR.parent / "frontend" / "dist"


def create_app(settings: Settings | None = None, dashboard_dir: Path = DASHBOARD_DIR) -> FastAPI:
    settings = settings or get_settings()
    database = Database(settings.database_url.get_secret_value())
    store = RunStore(database)
    manager = RunManager(store, settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database.create_schema()
        yield
        manager.shutdown()
        database.dispose()

    app = FastAPI(title="AI Agent Firewall Lab", lifespan=lifespan)
    app.state.settings = settings
    app.state.store = store
    app.state.manager = manager

    # Refusing other host names stops DNS rebinding from reaching this local server.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    app.add_exception_handler(SQLAlchemyError, _database_unavailable)
    app.include_router(router)
    if dashboard_dir.is_dir():
        app.mount("/", _Dashboard(directory=dashboard_dir, html=True))
    return app


async def _database_unavailable(request: Request, error: Exception) -> JSONResponse:
    # Only the type is logged: the message can include the connection string.
    logger.error("Database error on %s: %s", request.url.path, type(error).__name__)
    return JSONResponse({"detail": "The database is unavailable. Try again shortly."}, 503)


class _Dashboard(StaticFiles):
    """Serves index.html for unknown paths so client-side routes survive a reload."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except HTTPException as error:
            is_page = not path.startswith("api") and "." not in Path(path).name
            if error.status_code == 404 and is_page:
                return await super().get_response("index.html", scope)
            raise
