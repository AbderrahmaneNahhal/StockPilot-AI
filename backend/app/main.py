from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError

from app.api.v1.router import router
from app.core.config import get_settings
from app.core.errors import unexpected_error_handler, validation_error_handler
from app.core.middleware import BodyLimitMiddleware
from app.core.logging import RequestLoggingMiddleware, configure_logging
from app.db.session import get_engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_settings().signing_key()
    yield
    if get_engine.cache_info().currsize:
        get_engine().dispose()
        get_engine.cache_clear()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    application = FastAPI(
        title="StockPilot AI",
        description="Gestion spécialisée pour les grossistes en fournitures scolaires et bureautiques. Authentification et catalogue — Phase 1C.",
        version="0.4.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    application.add_middleware(RequestLoggingMiddleware)
    application.add_middleware(BodyLimitMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Accept", "Content-Type", "Authorization", "X-CSRF-Token"],
        expose_headers=["X-Request-ID"],
    )
    application.add_exception_handler(Exception, unexpected_error_handler)
    application.add_exception_handler(RequestValidationError, validation_error_handler)
    application.include_router(router, prefix="/api/v1")
    if settings.ai_answer_mode != "disabled":
        if settings.app_env != "test":
            raise RuntimeError("La passerelle IA fictive est réservée à la recette.")
        from app.modules.ai_gateway.routes import answer_router

        application.include_router(answer_router(settings.ai_answer_mode), prefix="/api/v1")
    if settings.ai_tools_recipe_enabled:
        if settings.app_env != "test" or settings.ai_answer_mode == "disabled":
            raise RuntimeError("Les outils IA exigent une recette isolée.")
        from app.modules.ai_gateway.tools_routes import tool_router

        application.include_router(tool_router(settings.ai_answer_mode))
    if settings.ai_agent_recipe_enabled and not settings.ai_conversation_recipe_enabled:
        raise ValueError("Agent recipe requires conversation recipe.")
    if settings.ai_conversation_recipe_enabled and not settings.ai_rag_recipe_enabled:
        raise RuntimeError("L'assistant conversationnel exige la recette RAG isolée.")
    if settings.ai_rag_recipe_enabled:
        if settings.app_env != "test" or settings.ai_answer_mode != "http" or not settings.ai_tools_recipe_enabled:
            raise RuntimeError("Le RAG extractif exige la recette HTTP isolée.")
        from app.modules.ai_gateway.rag_routes import rag_router

        application.include_router(rag_router(conversation_enabled=settings.ai_conversation_recipe_enabled))
        if settings.ai_agent_recipe_enabled:
            from app.modules.ai_gateway.agent_routes import agent_router

            application.include_router(agent_router())
    if settings.documents_mode != "disabled":
        from app.modules.documents.routes import router as documents_router

        application.include_router(documents_router, prefix="/api/v1")
    return application


app = create_app()
