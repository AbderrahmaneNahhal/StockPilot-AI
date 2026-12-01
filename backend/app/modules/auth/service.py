from datetime import timedelta
import hmac
import secrets
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.domain import audit, commit, database_conflicts
from app.modules.auth.models import AuthSession, LoginBucket, User
from app.modules.auth.permissions import unauthorized
from app.modules.auth.repository import find_user, revoke_user_sessions
from app.modules.auth.schemas import LoginInput, TokenRead, UserCreate, UserRead, UserUpdate
from app.modules.auth.security import (
    create_access_token,
    digest,
    dummy_hash,
    hash_password,
    now,
    password_hasher,
    verify_password,
)


def reserve_login_attempt(session: Session, username: str, ip: str) -> None:
    # PostgreSQL partagé : limites conservées lors d'un redémarrage / multi-worker.
    keys = [("account:" + username.casefold(), 5), ("ip:" + ip, 30)]
    for raw, limit in sorted(keys):
        key = hmac.new(get_settings().signing_key().encode(), raw.encode(), "sha256").hexdigest()
        session.execute(
            insert(LoginBucket)
            .values(key_hash=key, attempts=0, window_start=now())
            .on_conflict_do_nothing()
        )
        bucket = session.scalar(
            select(LoginBucket).where(LoginBucket.key_hash == key).with_for_update()
        )
        if bucket.window_start + timedelta(minutes=15) <= now():
            bucket.attempts, bucket.window_start = 0, now()
        if bucket.attempts >= limit:
            session.rollback()
            raise HTTPException(
                429,
                "Trop de tentatives. Réessayez dans quelques minutes.",
                headers={"Retry-After": "900"},
            )
        bucket.attempts += 1
    commit(session)


def issue_session(
    session: Session, user: User, auth_session: AuthSession | None = None
) -> tuple[TokenRead, str]:
    settings = get_settings()
    if auth_session is None:
        auth_session = AuthSession(
            id=uuid4(),
            user_id=user.id,
            expires_at=now() + timedelta(hours=settings.refresh_session_hours),
            revoked=False,
        )
        session.add(auth_session)
    refresh = str(auth_session.id) + "." + secrets.token_urlsafe(48)
    csrf = secrets.token_urlsafe(32)
    auth_session.refresh_hash = digest(refresh)
    auth_session.csrf_hash = digest(csrf)
    commit(session)
    token = create_access_token(user.id, auth_session.id)
    return (
        TokenRead(
            access_token=token,
            expires_in=settings.access_token_minutes * 60,
            csrf_token=csrf,
            user=UserRead.model_validate(user),
        ),
        refresh,
    )


def login(session: Session, data: LoginInput, ip: str) -> tuple[TokenRead, str]:
    reserve_login_attempt(session, data.username, ip)
    user = find_user(session, data.username)
    valid = verify_password(
        data.password.get_secret_value(), user.password_hash if user else dummy_hash()
    )
    if not valid or not user or not user.is_active:
        raise HTTPException(401, "Identifiants invalides.", headers={"WWW-Authenticate": "Bearer"})
    if password_hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(data.password.get_secret_value())
    audit(session, user.id, "user", user.id, "login", {})
    return issue_session(session, user)


def refresh_session(
    session: Session, refresh: str | None, csrf: str | None
) -> tuple[TokenRead, str]:
    try:
        session_id = UUID((refresh or "").split(".")[0])
    except ValueError:
        raise unauthorized() from None
    auth_session = session.scalar(
        select(AuthSession).where(AuthSession.id == session_id).with_for_update()
    )
    if not auth_session or auth_session.revoked or auth_session.expires_at <= now():
        raise unauthorized()
    if not csrf or not hmac.compare_digest(auth_session.csrf_hash, digest(csrf)):
        raise HTTPException(403, "Vérification CSRF incorrecte.")
    if not hmac.compare_digest(auth_session.refresh_hash, digest(refresh or "")):
        auth_session.revoked = True
        commit(session)
        raise unauthorized()
    user = session.get(User, auth_session.user_id)
    if not user or not user.is_active:
        raise unauthorized()
    return issue_session(session, user, auth_session)


def logout(session: Session, refresh: str | None, csrf: str | None) -> None:
    try:
        session_id = UUID((refresh or "").split(".")[0])
    except ValueError:
        return
    auth_session = session.scalar(
        select(AuthSession).where(AuthSession.id == session_id).with_for_update()
    )
    if auth_session and not auth_session.revoked:
        if (
            not csrf
            or not hmac.compare_digest(auth_session.csrf_hash, digest(csrf))
            or not hmac.compare_digest(auth_session.refresh_hash, digest(refresh or ""))
        ):
            raise HTTPException(403, "Vérification de session incorrecte.")
        auth_session.revoked = True
        audit(session, auth_session.user_id, "user", auth_session.user_id, "logout", {})
        commit(session)


def create_user(session: Session, data: UserCreate, actor_id: UUID | None) -> User:
    user = User(
        username=data.username,
        display_name=data.display_name,
        password_hash=hash_password(data.password.get_secret_value()),
        role=data.role,
        is_active=data.is_active,
        id=uuid4(),
    )
    session.add(user)
    audit(
        session,
        actor_id,
        "user",
        user.id,
        "create",
        {"role": user.role, "is_active": user.is_active},
    )
    commit(session)
    return user


@database_conflicts
def update_user(session: Session, user_id: UUID, data: UserUpdate, actor: User) -> User:
    # Une seule modification administrative concurrente pour protéger le dernier admin.
    session.execute(text("SELECT pg_advisory_xact_lock(71001)"))
    user = session.scalar(select(User).where(User.id == user_id).with_for_update())
    if not user:
        raise HTTPException(404, "Utilisateur introuvable.")
    changes = data.model_dump(exclude_none=True, exclude={"password"})
    removes_admin = (
        user.role == "ADMIN"
        and user.is_active
        and (
            changes.get("role", user.role) != "ADMIN"
            or not changes.get("is_active", user.is_active)
        )
    )
    if (
        removes_admin
        and (
            session.scalar(
                select(func.count()).select_from(User).where(User.role == "ADMIN", User.is_active)
            )
            or 0
        )
        <= 1
    ):
        raise HTTPException(409, "Le dernier administrateur actif doit être conservé.")
    for field, value in changes.items():
        setattr(user, field, value)
    if data.password:
        user.password_hash = hash_password(data.password.get_secret_value())
    if data.password or "role" in changes or "is_active" in changes:
        revoke_user_sessions(session, user.id)
    audit(
        session,
        actor.id,
        "user",
        user.id,
        "update",
        {**changes, "password_changed": bool(data.password)},
    )
    commit(session)
    return user
