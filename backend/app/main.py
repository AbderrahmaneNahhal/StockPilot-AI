from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import router
from app.core.config import get_settings
from app.core.errors import unexpected_error_handler
from app.core.logging import RequestLoggingMiddleware, configure_logging
from app.db.session import get_engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    if get_engine.cache_info().currsize:
        get_engine().dispose()
        get_engine.cache_clear()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    application = FastAPI(
        title="StockPilot AI",
        description="Socle technique de gestion spécialisée pour les grossistes en fournitures scolaires et bureautiques. Phase 0.",
        version="0.1.0",
        docs_url="/docs", redoc_url="/redoc", openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    application.add_middleware(RequestLoggingMiddleware)
    application.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins,
        allow_credentials=False, allow_methods=["GET"],
        allow_headers=["Accept", "Content-Type"], expose_headers=["X-Request-ID"],
    )
    application.add_exception_handler(Exception, unexpected_error_handler)
    application.include_router(router, prefix="/api/v1")
    return application


app = create_app()
