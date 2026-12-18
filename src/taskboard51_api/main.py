"""FastAPI entry point for taskboard51-api."""

from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from . import __version__
from .db import Database, DatabaseUnavailableError
from .logging_config import configure_logging
from .metrics import MetricsMiddleware
from .tasks import TaskStore
from .tasks import router as tasks_router
from .tracing import configure_tracing, tracing_enabled

configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"))
if tracing_enabled():
    configure_tracing()


class HealthResponse(BaseModel):
    status: str


def _database_unavailable(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": "The task store is unavailable. Try again later."},
    )


def create_app(database_url: str | None = None) -> FastAPI:
    """Build the application; nothing connects to the database until a request needs it."""
    app = FastAPI(title="taskboard51-api", version=__version__)
    database = Database(database_url)
    app.state.database = database
    app.state.task_store = TaskStore(database)
    app.add_middleware(MetricsMiddleware)
    app.add_exception_handler(DatabaseUnavailableError, _database_unavailable)
    app.include_router(tasks_router)
    if tracing_enabled():
        FastAPIInstrumentor.instrument_app(app)

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        """Liveness probe — returns 200 as long as the process is responding."""
        return HealthResponse(status="ok")

    @app.get("/ready", response_model=HealthResponse)
    def ready() -> HealthResponse | JSONResponse:
        """Readiness probe — 200 when the database answers, else 503."""
        if database.ping():
            return HealthResponse(status="ready")
        return JSONResponse(status_code=503, content={"detail": "The database cannot be reached."})

    @app.get("/ping")
    def ping() -> dict[str, str]:
        """Simple ping endpoint."""
        return {"pong": "taskboard51-api"}

    @app.get("/metrics")
    def metrics() -> Response:
        """Prometheus scrape endpoint."""
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
