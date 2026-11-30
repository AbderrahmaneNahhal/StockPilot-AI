import logging

from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

logger = logging.getLogger("stockpilot.errors")


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # FastAPI inclut autrement la valeur d'entrée, donc parfois un mot de passe.
    errors = [{key: item[key] for key in ("loc", "msg", "type")} for item in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    # Ne pas journaliser le message d'exception : une URL SQL peut contenir un secret.
    logger.error("unexpected_error request_id=%s type=%s", request_id, type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"detail": "Erreur interne du serveur", "request_id": request_id},
    )
