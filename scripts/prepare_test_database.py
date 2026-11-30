"""Crée uniquement stockpilot_test, sans toucher aux tables de développement."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from sqlalchemy import create_engine, text
from app.core.config import get_settings

engine = create_engine(
    get_settings().database_url.get_secret_value(),
    isolation_level="AUTOCOMMIT",
    hide_parameters=True,
)
try:
    with engine.connect() as connection:
        if not connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = 'stockpilot_test'")
        ):
            connection.execute(text("CREATE DATABASE stockpilot_test"))
    print("Base dédiée stockpilot_test disponible. Aucune table de développement modifiée.")
finally:
    engine.dispose()
