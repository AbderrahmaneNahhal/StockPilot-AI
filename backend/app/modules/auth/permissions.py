from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.modules.auth.models import AuthSession, User
from app.modules.auth.security import decode_access_token, now

bearer = HTTPBearer(auto_error=False)
PERMISSIONS = {
    "ADMIN": {
        "catalog.read",
        "catalog.write",
        "users.manage",
        "customers.read",
        "customers.write",
        "suppliers.manage",
        "imports.manage",
        "stocks.read",
        "stocks.write",
        "documents.manage",
    },
    "STOCK_MANAGER": {"catalog.read", "catalog.write", "suppliers.manage", "imports.manage", "stocks.read", "stocks.write", "documents.manage"},
    "SALES_AGENT": {"catalog.read", "customers.read", "stocks.read"},
    "CUSTOMER": set(),
}


def unauthorized() -> HTTPException:
    return HTTPException(
        401, "Session absente, expirée ou révoquée.", headers={"WWW-Authenticate": "Bearer"}
    )


def current_user(
    session: Annotated[Session, Depends(get_session)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if credentials is None:
        raise unauthorized()
    try:
        claims = decode_access_token(credentials.credentials)
        if claims["typ"] != "access":
            raise ValueError
        user_id, session_id = UUID(claims["sub"]), UUID(claims["sid"])
    except (jwt.InvalidTokenError, ValueError, KeyError, TypeError):
        raise unauthorized() from None
    return active_session_user(session, user_id, session_id)


def active_session_user(session: Session, user_id: UUID, session_id: UUID) -> User:
    user = session.get(User, user_id)
    auth_session = session.get(AuthSession, session_id)
    if (
        not user
        or not user.is_active
        or not auth_session
        or auth_session.user_id != user_id
        or auth_session.revoked
        or auth_session.expires_at <= now()
    ):
        raise unauthorized()
    return user


CurrentUser = Annotated[User, Depends(current_user)]
Database = Annotated[Session, Depends(get_session)]


def require(permission: str) -> Callable:
    def check(user: CurrentUser) -> User:
        if permission not in PERMISSIONS[user.role]:
            raise HTTPException(403, "Votre rôle ne permet pas cette opération.")
        return user

    return check


CatalogReader = Annotated[User, Depends(require("catalog.read"))]
CatalogWriter = Annotated[User, Depends(require("catalog.write"))]
Admin = Annotated[User, Depends(require("users.manage"))]
CustomerReader = Annotated[User, Depends(require("customers.read"))]
CustomerWriter = Annotated[User, Depends(require("customers.write"))]
SupplierManager = Annotated[User, Depends(require("suppliers.manage"))]
ImportManager = Annotated[User, Depends(require("imports.manage"))]
