from fastapi import APIRouter

from app.api.v1.health import router as health_router
from app.modules.auth.routes import router as auth_router, users_router
from app.modules.catalog.routes import router as catalog_router

router = APIRouter()
router.include_router(health_router)
router.include_router(auth_router)
router.include_router(users_router)
router.include_router(catalog_router)
