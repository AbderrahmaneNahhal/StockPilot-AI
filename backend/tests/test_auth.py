from datetime import timedelta
import secrets

import pytest
from sqlalchemy import select

from app.modules.auth.models import AuthSession
from app.modules.auth.security import create_access_token, now
from app.modules.auth.schemas import LoginInput, PasswordUpdate, UserCreate, UserUpdate


def test_auth_schemas_preserve_exact_secret_and_normalize_only_names():
    password = " " + secrets.token_urlsafe(24) + "é!$ "
    created = UserCreate(
        username=" ADMIN@StockPilot.local ",
        display_name=" Fictif ",
        password=password,
        role="ADMIN",
    )
    login = LoginInput(username=" ADMIN@StockPilot.local ", password=password)
    changed = PasswordUpdate(current_password=password, new_password=password)
    updated = UserUpdate(password=password, display_name=" Fictif ")
    assert created.username == login.username == "admin@stockpilot.local"
    assert created.display_name == updated.display_name == "Fictif"
    for secret in (
        created.password,
        login.password,
        changed.current_password,
        changed.new_password,
        updated.password,
    ):
        assert secret.get_secret_value() == password
    with pytest.raises(ValueError):
        UserUpdate(password=" " * 12)


def test_login_profile_and_no_password_data(api_client, accounts):
    response = api_client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": accounts["password"]}
    )
    assert response.status_code == 200
    assert "HttpOnly" in response.headers.get_list("set-cookie")[0]
    assert "SameSite=strict" in response.headers.get_list("set-cookie")[0]
    assert "password" not in response.json()["user"]
    assert "password_hash" not in response.text
    assert accounts["password"] not in response.text
    profile = api_client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer " + response.json()["access_token"]}
    )
    assert profile.status_code == 200
    assert profile.json()["role"] == "ADMIN"


@pytest.mark.parametrize("username", ["admin", "absent"])
def test_invalid_credentials(api_client, accounts, username):
    response = api_client.post(
        "/api/v1/auth/login", json={"username": username, "password": "incorrect fictitious"}
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Identifiants invalides."


def test_expired_invalid_and_missing_token(api_client, accounts, auth_headers, db):
    auth_headers()
    auth_session = db.scalar(
        select(AuthSession).where(AuthSession.user_id == accounts["users"]["ADMIN"].id)
    )
    expired = create_access_token(
        accounts["users"]["ADMIN"].id, auth_session.id, expires_at=now() - timedelta(seconds=1)
    )
    for headers in [
        {},
        {"Authorization": "Bearer invalid"},
        {"Authorization": "Bearer " + expired},
    ]:
        assert api_client.get("/api/v1/products", headers=headers).status_code == 401


@pytest.mark.parametrize("role", ["STOCK_MANAGER", "SALES_AGENT", "CUSTOMER"])
def test_admin_endpoints_require_admin(api_client, auth_headers, role):
    assert api_client.get("/api/v1/users", headers=auth_headers(role)).status_code == 403


def test_customer_cannot_read_internal_catalog(api_client, auth_headers):
    assert api_client.get("/api/v1/products", headers=auth_headers("CUSTOMER")).status_code == 403


def test_sales_cannot_write(api_client, auth_headers, product_payload):
    assert (
        api_client.post(
            "/api/v1/products", json=product_payload, headers=auth_headers("SALES_AGENT")
        ).status_code
        == 403
    )


def test_account_deactivation_invalidates_existing_tokens(api_client, accounts, auth_headers):
    sales = auth_headers("SALES_AGENT")
    admin = auth_headers()
    response = api_client.patch(
        f'/api/v1/users/{accounts["users"]["SALES_AGENT"].id}',
        json={"is_active": False},
        headers=admin,
    )
    assert response.status_code == 200
    assert api_client.get("/api/v1/products", headers=sales).status_code == 401
    assert (
        api_client.post(
            "/api/v1/auth/login", json={"username": "sales_agent", "password": accounts["password"]}
        ).status_code
        == 401
    )


def test_rate_limit_is_persistent_in_database(api_client, accounts):
    for _ in range(5):
        assert (
            api_client.post(
                "/api/v1/auth/login", json={"username": "admin", "password": "invalid"}
            ).status_code
            == 401
        )
    response = api_client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": accounts["password"]}
    )
    assert response.status_code == 429
    assert response.headers["retry-after"] == "900"


def test_refresh_rotation_csrf_origin_and_effective_logout(api_client, accounts):
    login = api_client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": accounts["password"]}
    ).json()
    old_refresh = api_client.cookies.get("sp_refresh")
    assert api_client.post("/api/v1/auth/refresh").status_code == 403
    csrf = {"X-CSRF-Token": login["csrf_token"]}
    assert (
        api_client.post(
            "/api/v1/auth/refresh", headers={**csrf, "Origin": "https://untrusted.example"}
        ).status_code
        == 403
    )
    refreshed = api_client.post("/api/v1/auth/refresh", headers=csrf)
    assert refreshed.status_code == 200
    assert api_client.cookies.get("sp_refresh") != old_refresh
    token = refreshed.json()["access_token"]
    assert (
        api_client.post(
            "/api/v1/auth/logout", headers={"X-CSRF-Token": refreshed.json()["csrf_token"]}
        ).status_code
        == 204
    )
    assert (
        api_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + token}).status_code
        == 401
    )


def test_logout_rejects_pre_logout_access_tokens_and_refresh_replay(api_client, accounts, db):
    initial = api_client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": accounts["password"]}
    ).json()
    refreshed = api_client.post(
        "/api/v1/auth/refresh", headers={"X-CSRF-Token": initial["csrf_token"]}
    ).json()
    saved_refresh = api_client.cookies.get("sp_refresh")
    csrf = refreshed["csrf_token"]
    assert api_client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 204
    assert (
        api_client.cookies.get("sp_refresh") is None and api_client.cookies.get("sp_csrf") is None
    )
    assert db.scalar(select(AuthSession)).revoked
    for token in (initial["access_token"], refreshed["access_token"]):
        for route in ("/api/v1/auth/me", "/api/v1/products"):
            assert (
                api_client.get(route, headers={"Authorization": "Bearer " + token}).status_code
                == 401
            )
    api_client.cookies.set("sp_refresh", saved_refresh, path="/api/v1/auth")
    api_client.cookies.set("sp_csrf", csrf, path="/")
    assert (
        api_client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf}).status_code == 401
    )


def test_create_update_users_and_last_admin_guard(api_client, auth_headers, accounts):
    admin = auth_headers()
    password = secrets.token_urlsafe(18)
    response = api_client.post(
        "/api/v1/users",
        headers=admin,
        json={
            "username": "new.employee",
            "display_name": "Employé fictif",
            "password": password,
            "role": "STOCK_MANAGER",
        },
    )
    assert response.status_code == 201
    assert password not in response.text and "password_hash" not in response.text
    assert api_client.get("/api/v1/users?page_size=2", headers=admin).json()["total"] == 5
    assert (
        api_client.get(f'/api/v1/users/{response.json()["id"]}', headers=admin).status_code == 200
    )
    assert (
        api_client.patch(
            f'/api/v1/users/{accounts["users"]["ADMIN"].id}',
            headers=admin,
            json={"role": "CUSTOMER"},
        ).status_code
        == 409
    )


def test_validation_never_echoes_password(api_client, auth_headers):
    secret_input = "Ab!1"
    response = api_client.post(
        "/api/v1/users",
        headers=auth_headers(),
        json={
            "username": "abc",
            "display_name": "Fictif",
            "password": secret_input,
            "role": "CUSTOMER",
        },
    )
    assert response.status_code == 422
    assert secret_input not in response.text and '"input"' not in response.text


def test_refresh_rejects_expired_database_session(api_client, accounts, db):
    response = api_client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": accounts["password"]}
    ).json()
    auth_session = db.scalar(select(AuthSession))
    auth_session.expires_at = now() - timedelta(seconds=1)
    db.commit()
    assert (
        api_client.post(
            "/api/v1/auth/refresh", headers={"X-CSRF-Token": response["csrf_token"]}
        ).status_code
        == 401
    )


def test_secure_cookies_in_production(api_client, accounts, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "app_env", "production")
    response = api_client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": accounts["password"]}
    )
    assert response.status_code == 200
    assert all("Secure" in item for item in response.headers.get_list("set-cookie"))


def test_password_change_revokes_all_existing_access(api_client, auth_headers, accounts):
    headers = auth_headers()
    response = api_client.post(
        "/api/v1/auth/password",
        headers=headers,
        json={"current_password": accounts["password"], "new_password": secrets.token_urlsafe(24)},
    )
    assert response.status_code == 204
    assert api_client.get("/api/v1/auth/me", headers=headers).status_code == 401
