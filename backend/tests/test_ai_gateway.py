from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException, Request, Response
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import QueuePool

from app.core.config import Settings, get_settings
from app.main import create_app


def test_disabled_by_default_and_recipes_cannot_enable_production(monkeypatch):
    assert Settings.model_fields["ai_answer_mode"].default == "disabled"
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_answer_mode", "disabled")
    assert "/api/v1/ai/answers" not in create_app().openapi()["paths"]
    monkeypatch.setattr(settings, "ai_answer_mode", "http")
    monkeypatch.setattr(settings, "app_env", "production")
    with pytest.raises(RuntimeError, match="recette"):
        create_app()


@pytest.mark.parametrize("revoke", (False, True))
def test_gateway_releases_the_only_sql_connection_and_revalidates(monkeypatch, revoke):
    from app.modules.ai_gateway import routes
    from packages.answer_service import http
    from packages.answer_service.fixture import FIXTURE_QUESTION, FixtureAnswerService
    from packages.contracts.v1 import AnswerQuestion

    engine = create_engine("sqlite://", poolclass=QueuePool, pool_size=1, max_overflow=0, pool_timeout=.05)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE fixture (access INT)"))
        connection.execute(text("INSERT INTO fixture VALUES (1)"))
    checks = []

    def current_user(session, _credentials):
        value = session.scalar(text("SELECT access FROM fixture"))
        checks.append(value)
        if revoke and value == 2:
            raise HTTPException(401)
        return SimpleNamespace(id=uuid4(), role="ADMIN")

    class ObservedHttp:
        def __init__(self, *_args):
            pass

        def answer(self, data):
            assert engine.pool.checkedout() == 0
            with engine.begin() as connection:
                connection.execute(text("UPDATE fixture SET access=2"))
            return FixtureAnswerService().answer(data)

    monkeypatch.setattr(routes, "current_user", current_user)
    monkeypatch.setattr(routes, "decode_access_token", lambda _token: {"sid": str(uuid4())})
    monkeypatch.setattr(http, "HttpAnswerService", ObservedHttp)
    endpoint = routes.answer_router("http").routes[0].endpoint
    request = Request({"type": "http", "app": SimpleNamespace(state=SimpleNamespace(
        answer_transport=None, answer_signing_key=None
    ))})
    credentials = SimpleNamespace(credentials="fixture")
    data = AnswerQuestion(request_id=uuid4(), question=FIXTURE_QUESTION)
    with Session(engine) as session:
        if revoke:
            with pytest.raises(HTTPException) as error:
                endpoint(data, request, Response(), session, credentials)
            assert error.value.status_code == 401
        else:
            assert endpoint(data, request, Response(), session, credentials).status == "answered"
    assert checks == [1, 2] and engine.pool.checkedout() == 0
    engine.dispose()


def test_reverse_profile_rechecks_live_session_and_is_read_only(db, accounts):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from app.modules.ai_gateway.tool_authorization import authorize_tool_read
    from app.modules.auth.models import AuthSession
    from app.modules.auth.security import now
    from packages.interservice.delegation import TOOL_READ, ForbiddenDelegation, issue

    user = accounts["users"]["SALES_AGENT"]
    auth_session = AuthSession(user_id=user.id, expires_at=now() + timedelta(minutes=2),
                               refresh_hash="fixture", csrf_hash="fixture")
    db.add(auth_session)
    db.flush()
    key = Ed25519PrivateKey.generate()
    captured = set()

    def consume_once(grant):
        if grant.token_id in captured:
            return False
        captured.add(grant.token_id)
        return True

    request_id = uuid4()
    body = {"capability": "stock.available.read", "product_ref": "FIXTURE"}

    def mint(payload=body):
        return issue(key, TOOL_READ, user.id, auth_session.id, request_id, payload)

    token = mint()
    assert authorize_tool_read(db, token, key.public_key(), request_id, body, consume_once).id == user.id
    with pytest.raises(ForbiddenDelegation):
        authorize_tool_read(db, token, key.public_key(), request_id, body, consume_once)
    mutation = {**body, "capability": "stock.write"}
    with pytest.raises(ForbiddenDelegation):
        authorize_tool_read(db, mint(mutation), key.public_key(), request_id, mutation, consume_once)
    auth_session.revoked = True
    db.flush()
    with pytest.raises(HTTPException) as error:
        authorize_tool_read(db, mint(), key.public_key(), request_id, body, consume_once)
    assert error.value.status_code == 401
