import hmac
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from app.core.config import get_settings
from app.core.domain import Page, audit, commit
from app.modules.auth import repository, service
from app.modules.auth.models import User
from app.modules.auth.permissions import Admin, CurrentUser, Database
from app.modules.auth.schemas import (
    LoginInput,
    PasswordUpdate,
    ProfileUpdate,
    TokenRead,
    UserCreate,
    UserRead,
    UserUpdate,
)
from app.modules.auth.security import hash_password, verify_password

router = APIRouter(tags=["Authentification"])
users_router = APIRouter(prefix="/users", tags=["Utilisateurs"])
REFRESH_COOKIE = "sp_refresh"
CSRF_COOKIE = "sp_csrf"
COOKIE_PATH = "/api/v1/auth"


def trusted_origin(request: Request) -> None:
    # Login inclus : protège contre login-CSRF. Les clients CLI sans Origin restent
    # possibles ; refresh/logout exigent toujours le double jeton lié à la session.
    origin = request.headers.get("origin")
    if origin and origin not in get_settings().cors_origins:
        raise HTTPException(403, "Origine de requête non autorisée.")
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Requête intersite refusée.")


def csrf_value(request: Request) -> str:
    header = request.headers.get("x-csrf-token", "")
    cookie = request.cookies.get(CSRF_COOKIE, "")
    if not header or not cookie or not hmac.compare_digest(header, cookie):
        raise HTTPException(403, "Vérification CSRF requise.")
    return header


def set_session_cookies(response: Response, result: TokenRead, refresh: str) -> None:
    settings = get_settings()
    for name, value, http_only in [
        (REFRESH_COOKIE, refresh, True),
        (CSRF_COOKIE, result.csrf_token, False),
    ]:
        response.set_cookie(
            name,
            value,
            max_age=settings.refresh_session_hours * 3600,
            httponly=http_only,
            secure=settings.secure_cookies,
            samesite="strict",
            path=COOKIE_PATH if http_only else "/",
        )
    response.headers["Cache-Control"] = "no-store"


@router.post("/auth/login", response_model=TokenRead, dependencies=[Depends(trusted_origin)])
def login(data: LoginInput, request: Request, response: Response, session: Database):
    result, refresh = service.login(
        session, data, request.client.host if request.client else "unknown"
    )
    set_session_cookies(response, result, refresh)
    return result


@router.post("/auth/refresh", response_model=TokenRead, dependencies=[Depends(trusted_origin)])
def refresh(request: Request, response: Response, session: Database):
    result, token = service.refresh_session(
        session, request.cookies.get(REFRESH_COOKIE), csrf_value(request)
    )
    set_session_cookies(response, result, token)
    return result


@router.post("/auth/logout", status_code=204, dependencies=[Depends(trusted_origin)])
def logout(request: Request, response: Response, session: Database):
    service.logout(session, request.cookies.get(REFRESH_COOKIE), csrf_value(request))
    response.delete_cookie(
        REFRESH_COOKIE,
        path=COOKIE_PATH,
        secure=get_settings().secure_cookies,
        httponly=True,
        samesite="strict",
    )
    response.delete_cookie(
        CSRF_COOKIE, path="/", secure=get_settings().secure_cookies, samesite="strict"
    )
    response.headers["Cache-Control"] = "no-store"


@router.get("/auth/me", response_model=UserRead)
def me(user: CurrentUser, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return user


@router.patch("/auth/me", response_model=UserRead)
def update_profile(data: ProfileUpdate, user: CurrentUser, session: Database):
    user.display_name = data.display_name
    audit(session, user.id, "user", user.id, "profile_update", {"display_name": user.display_name})
    commit(session)
    return user


@router.post("/auth/password", status_code=204)
def change_password(data: PasswordUpdate, user: CurrentUser, session: Database):
    if not verify_password(data.current_password.get_secret_value(), user.password_hash):
        raise HTTPException(400, "Mot de passe actuel incorrect.")
    user.password_hash = hash_password(data.new_password.get_secret_value())
    repository.revoke_user_sessions(session, user.id)
    audit(session, user.id, "user", user.id, "password_change", {})
    commit(session)


@users_router.get("", response_model=Page[UserRead])
def list_users(
    actor: Admin,
    session: Database,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str = Query("", max_length=120),
):
    items, total = repository.list_users(session, page, page_size, q)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@users_router.post("", response_model=UserRead, status_code=201)
def create_user(data: UserCreate, actor: Admin, session: Database):
    return service.create_user(session, data, actor.id)


@users_router.get("/{user_id}", response_model=UserRead)
def read_user(user_id: UUID, actor: Admin, session: Database):
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(404, "Utilisateur introuvable.")
    return user


@users_router.patch("/{user_id}", response_model=UserRead)
def update_user(user_id: UUID, data: UserUpdate, actor: Admin, session: Database):
    return service.update_user(session, user_id, data, actor)
