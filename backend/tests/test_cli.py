from contextlib import nullcontext
import secrets
import sys
import warnings

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app import cli
from app.core.models import AuditEvent
from app.modules.auth.models import AuthSession, LoginBucket, User
from app.modules.auth.security import verify_password
from app.modules.catalog.models import Barcode, Product


def test_first_admin_uses_private_environment_and_never_echoes_password(db, monkeypatch, capsys):
    password = secrets.token_urlsafe(24)
    monkeypatch.setenv("STOCKPILOT_ADMIN_PASSWORD", password)
    monkeypatch.setattr(cli, "Session", lambda engine: nullcontext(db))
    cli.bootstrap_admin("first.admin", "Administrateur de test")
    user = db.scalar(select(User).where(User.username == "first.admin"))
    assert user.role == "ADMIN" and user.password_hash.startswith("$argon2id$")
    assert verify_password(password, user.password_hash)
    assert password not in capsys.readouterr().out
    with pytest.raises(ValueError):
        cli.bootstrap_admin("another.admin", "Second administrateur")


def test_demo_generation_is_fictitious_and_idempotent(db, monkeypatch):
    monkeypatch.setattr(cli, "Session", lambda engine: nullcontext(db))
    cli.seed_demo()
    cli.seed_demo()
    assert db.scalar(select(func.count()).select_from(Product)) == 30
    assert db.scalar(select(func.count()).select_from(Product).where(Product.is_demo)) == 30
    assert db.scalar(select(func.count()).select_from(Product).where(Product.is_active)) == 27
    assert (
        db.scalar(select(func.count()).select_from(Barcode).where(Barcode.kind == "MANUFACTURER"))
        > 0
    )
    assert (
        db.scalar(select(func.count()).select_from(Barcode).where(Barcode.kind == "INTERNAL")) > 0
    )


def masked_input(monkeypatch, password, confirmation=None):
    values = iter([password, password if confirmation is None else confirmation])
    monkeypatch.setattr(cli, "getpass", lambda prompt: next(values))


def test_interactive_bootstrap_email_can_login_without_transforming_password(
    db, api_client, monkeypatch, capsys
):
    password = " " + secrets.token_urlsafe(24) + "é!$ "
    monkeypatch.delenv("STOCKPILOT_ADMIN_PASSWORD", raising=False)
    masked_input(monkeypatch, password)
    monkeypatch.setattr(cli, "Session", lambda engine: nullcontext(db))
    cli.bootstrap_admin("  ADMIN@StockPilot.local  ", "Administrateur fictif")
    user = db.scalar(select(User))
    assert user.username == "admin@stockpilot.local"
    response = api_client.post(
        "/api/v1/auth/login",
        json={"username": " ADMIN@StockPilot.local ", "password": password},
    )
    assert response.status_code == 200
    assert response.json()["user"]["id"] == str(user.id)
    assert password not in capsys.readouterr().out
    # Les espaces du mot de passe ne doivent pas être supprimés silencieusement.
    assert (
        api_client.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password.strip()},
        ).status_code
        == 401
    )


def test_reset_password_revokes_sessions_and_preserves_account_and_limits(
    db, api_client, accounts, auth_headers, monkeypatch, capsys
):
    headers = auth_headers()
    user = accounts["users"]["ADMIN"]
    original = (user.id, user.username, user.display_name, user.role, user.is_active)
    buckets = [
        (item.key_hash, item.attempts, item.window_start)
        for item in db.scalars(select(LoginBucket))
    ]
    password = " " + secrets.token_urlsafe(24) + "é!$ "
    masked_input(monkeypatch, password)
    monkeypatch.setenv("STOCKPILOT_ADMIN_PASSWORD", secrets.token_urlsafe(24))
    monkeypatch.setattr(cli, "Session", lambda engine: nullcontext(db))
    cli.reset_password(" ADMIN ")
    assert original == (user.id, user.username, user.display_name, user.role, user.is_active)
    assert buckets == [
        (item.key_hash, item.attempts, item.window_start)
        for item in db.scalars(select(LoginBucket))
    ]
    assert all(item.revoked for item in db.scalars(select(AuthSession)))
    assert api_client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert (
        api_client.post(
            "/api/v1/auth/login", json={"username": user.username, "password": accounts["password"]}
        ).status_code
        == 401
    )
    assert (
        api_client.post(
            "/api/v1/auth/login", json={"username": user.username, "password": password}
        ).status_code
        == 200
    )
    event = db.scalar(select(AuditEvent).where(AuditEvent.action == "password_reset_cli"))
    assert event.entity_id == user.id and event.actor_id is None
    assert event.changes == {"source": "local_cli", "sessions_revoked": True}
    output = capsys.readouterr().out
    assert password not in output and user.password_hash not in output


def test_reset_password_does_not_reactivate_or_elevate_user(db, accounts, monkeypatch):
    user = accounts["users"]["CUSTOMER"]
    user.is_active = False
    db.commit()
    masked_input(monkeypatch, secrets.token_urlsafe(24))
    monkeypatch.setattr(cli, "Session", lambda engine: nullcontext(db))
    cli.reset_password(user.username)
    assert not user.is_active and user.role == "CUSTOMER"


@pytest.mark.parametrize("confirmation", ["different-fictitious", None])
def test_reset_password_rejects_mismatch_or_short_input_without_mutation(
    db, accounts, monkeypatch, confirmation
):
    user = accounts["users"]["ADMIN"]
    original_hash = user.password_hash
    masked_input(monkeypatch, "short", confirmation)
    monkeypatch.setattr(cli, "Session", lambda engine: nullcontext(db))
    with pytest.raises(ValueError):
        cli.reset_password(user.username)
    assert user.password_hash == original_hash
    assert db.scalar(select(func.count()).select_from(AuditEvent)) == 0


def test_reset_unknown_user_never_creates_account(db, monkeypatch):
    masked_input(monkeypatch, secrets.token_urlsafe(24))
    monkeypatch.setattr(cli, "Session", lambda engine: nullcontext(db))
    with pytest.raises(ValueError, match="Utilisateur introuvable"):
        cli.reset_password("absent@stockpilot.local")
    assert db.scalar(select(func.count()).select_from(User)) == 0


def test_password_prompt_refuses_getpass_echo_fallback(monkeypatch):
    def unavailable(prompt):
        warnings.warn("No protected terminal", cli.GetPassWarning)
        pytest.fail("Le repli non masqué ne doit jamais être atteint")

    monkeypatch.setattr(cli, "getpass", unavailable)
    with pytest.raises(ValueError, match="Saisie masquée indisponible"):
        cli.prompt_new_password()


@pytest.mark.parametrize("private_input", ["short!", "x" * 129, " " * 12])
def test_cli_validation_explains_password_policy_without_printing_input(monkeypatch, capsys, private_input):
    masked_input(monkeypatch, private_input)
    monkeypatch.setattr(sys, "argv", ["stockpilot", "reset-password", "--username", "admin"])
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 1
    output = capsys.readouterr().out
    assert "12 à 128 caractères" in output
    assert private_input not in output


def test_cli_reset_reports_only_the_sqlstate(monkeypatch, capsys):
    class DatabaseFailure(Exception):
        sqlstate = "42501"

    def refuse(_username):
        raise OperationalError("requête de test", {"password": "fixture-confidentielle"}, DatabaseFailure("détail privé"))

    monkeypatch.setattr(cli, "reset_password", refuse)
    monkeypatch.setattr(sys, "argv", ["stockpilot", "reset-password", "--username", "admin"])
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 1
    assert capsys.readouterr().out.strip() == "Réinitialisation non confirmée par PostgreSQL (SQLSTATE 42501)."
