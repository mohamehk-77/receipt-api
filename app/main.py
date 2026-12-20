"""FastAPI application entry point for Receipt API."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

import app.database as database
import app.models  # noqa: F401 - ensure ORM models are registered on Base.metadata
from app.routers import auth, cases, patients, services, users
from app.schemas import HealthResponse

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize database schema on application startup."""
    database.Base.metadata.create_all(bind=database.engine)
    yield


app = FastAPI(
    title="Receipt API (إذن القبض)",
    version="0.2.0",
    description="Hospital reception paid-case and receipt voucher API.",
    lifespan=lifespan,
)


@app.exception_handler(Exception)
async def global_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """Log unhandled exceptions with traceback and return a generic 500 payload."""
    logger.exception(
        "Unhandled error during %s %s: %s",
        request.method,
        request.url.path,
        exc,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


@app.get("/health", response_model=HealthResponse, tags=["Health"])
def health_check(db: Session = Depends(database.get_db)) -> HealthResponse:
    """Verify application and database connectivity."""
    db.execute(text("SELECT 1"))
    return HealthResponse(status="ok", database="connected")


app.include_router(auth.router)
app.include_router(users.router)
app.include_router(patients.router)
app.include_router(services.router)
app.include_router(cases.router)
