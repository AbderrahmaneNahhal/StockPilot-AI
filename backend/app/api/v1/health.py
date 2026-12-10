import logging
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import check_database
from app.db.schema import IncompatibleSchema
from app.core.config import get_settings
from app.modules.auth.permissions import Database
from app.modules.documents.availability import document_status

router = APIRouter(tags=["Santé"])
logger = logging.getLogger("stockpilot.health")


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str = "stockpilot-api"
    version: str = "0.4.0"


class ReadyResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    database: Literal["up", "down"]


@router.get("/health", response_model=HealthResponse, summary="Vérifier le processus API")
def health() -> HealthResponse:
    return HealthResponse()


@router.get("/capabilities")
def capabilities(session: Database) -> dict[str, str]:
    if get_settings().documents_mode == "disabled":
        return {"documents": "disabled"}
    return {"documents": document_status(session)}


@router.get(
    "/ready",
    response_model=ReadyResponse,
    responses={503: {"model": ReadyResponse, "description": "PostgreSQL indisponible"}},
    summary="Vérifier la disponibilité de PostgreSQL",
)
def ready() -> ReadyResponse | JSONResponse:
    try:
        check_database()
    except (SQLAlchemyError, IncompatibleSchema):
        logger.warning("database_readiness_failed")
        return JSONResponse(
            status_code=503,
            content=ReadyResponse(status="not_ready", database="down").model_dump(),
        )
    return ReadyResponse(status="ready", database="up")
