import os

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.db.session import check_database, get_engine


@pytest.mark.integration
@pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION") != "1", reason="Activer RUN_DB_INTEGRATION=1 avec PostgreSQL"
)
def test_real_postgresql_connection_and_baseline(integration_engine):
    check_database()
    with get_engine().connect() as connection:
        assert connection.scalar(text("SELECT version()")).startswith("PostgreSQL")
        assert (
            connection.scalar(text("SELECT version_num FROM alembic_version"))
            == ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
        )
