import os

import pytest
from sqlalchemy import text

from app.db.session import check_database, get_engine


@pytest.mark.integration
@pytest.mark.skipif(os.getenv("RUN_DB_INTEGRATION") != "1", reason="Activer RUN_DB_INTEGRATION=1 avec PostgreSQL")
def test_real_postgresql_connection_and_baseline():
    check_database()
    with get_engine().connect() as connection:
        assert connection.scalar(text("SELECT version()" )).startswith("PostgreSQL")
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0001_baseline"
