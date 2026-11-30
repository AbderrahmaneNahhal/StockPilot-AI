from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.modules.auth.models import AuthSession, User


def find_user(session: Session, username: str) -> User | None:
    return session.scalar(select(User).where(User.username == username.casefold()))


def list_users(session: Session, page: int, page_size: int, q: str) -> tuple[list[User], int]:
    statement = select(User)
    if q:
        statement = statement.where(
            User.username.icontains(q, autoescape=True)
            | User.display_name.icontains(q, autoescape=True)
        )
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    items = session.scalars(
        statement.order_by(User.username, User.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), total


def revoke_user_sessions(session: Session, user_id: UUID) -> None:
    session.execute(update(AuthSession).where(AuthSession.user_id == user_id).values(revoked=True))
