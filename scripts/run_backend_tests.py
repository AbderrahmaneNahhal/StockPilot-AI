"""Exécute les tests PostgreSQL exclusivement dans une base dont le nom finit par _test."""

from pathlib import Path
import os
import secrets
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
from sqlalchemy.engine import make_url
from app.core.config import get_settings

url = make_url(
    os.environ.get("TEST_DATABASE_URL") or get_settings().database_url.get_secret_value()
)
if not os.environ.get("TEST_DATABASE_URL"):
    url = url.set(database="stockpilot_test")
if not url.database or not url.database.endswith("_test"):
    raise SystemExit("Tests refusés : le nom de base doit se terminer par _test.")
if url.host == "localhost":
    url = url.set(host="127.0.0.1")
os.environ.update(
    DATABASE_URL=url.render_as_string(hide_password=False),
    TEST_DATABASE_URL=url.render_as_string(hide_password=False),
    APP_ENV="test",
    JWT_SECRET=secrets.token_urlsafe(64),
    RUN_DB_INTEGRATION="1",
)
get_settings.cache_clear()
os.chdir(root / "backend")
import pytest

raise SystemExit(pytest.main(sys.argv[1:] or ["-q"]))
