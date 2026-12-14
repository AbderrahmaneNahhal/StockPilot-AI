"""Run focused backend regressions against a disposable database in this recipe."""

import os
import sys

sys.path.insert(0, "/recipe")
from recipe import ADMIN, admin, business_url


def main():
    database = "stockpilot_phase3a1_regression_test"
    with admin(autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (database,)).fetchone():
            conn.execute("CREATE DATABASE stockpilot_phase3a1_regression_test")
        conn.execute("REVOKE ALL ON DATABASE stockpilot_phase3a1_regression_test FROM PUBLIC")
    with admin(database) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    os.environ["TEST_DATABASE_URL"] = os.environ["DATABASE_URL"] = business_url(database, ADMIN, "postgres_admin")
    import pytest

    return pytest.main(["-q", "-p", "no:cacheprovider", "--junitxml=/evidence21/backend.xml",
                        "tests/test_ai_gateway.py", "tests/test_auth.py", "tests/test_catalog_matching.py",
                        "tests/test_catalog_vectors.py", "tests/test_phase2c1.py", "tests/test_stock_integrity.py"])


if __name__ == "__main__":
    raise SystemExit(main())
