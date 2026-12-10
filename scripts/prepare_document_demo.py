"""Prepare the isolated document demo credentials and optional sample accounts."""

import argparse
import json
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".cache/documents-demo"
DATABASE = "stockpilot_e2e_documents_demo_test"
URL = f"postgresql+psycopg://documents_demo:documents_local_fixture_only@127.0.0.1:55481/{DATABASE}"
BASE_URL = "http://127.0.0.1:55181"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", action="store_true", help="Créer les comptes fictifs dans la base Docker de recette uniquement.")
    parser.add_argument("--test-run", action="store_true", help="Créer des comptes dédiés à une nouvelle exécution Chromium.")
    parser.add_argument("--capture-dir", type=Path, help="Dossier de captures pour cette exécution de recette.")
    parser.add_argument("--catalog-matching", action="store_true", help="Inclure le scénario de rapprochement catalogue.")
    parser.add_argument("--catalog-retrieval", action="store_true", help="Inclure les parcours de recherche hybride en recette.")
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    key = WORK / "jwt-demo-signing.key"
    if not key.exists():
        key.write_text(secrets.token_urlsafe(64), encoding="ascii")
    if not key.is_file():
        raise RuntimeError("Le chemin local de la clé de recette doit être un fichier.")
    config = WORK / ("playwright.run.json" if args.test_run else "playwright.local.json")
    if args.test_run or not config.exists():
        suffix = "-" + secrets.token_hex(4) if args.test_run else ""
        config.write_text(json.dumps({
            "database": DATABASE, "base_url": BASE_URL, "api_url": "http://127.0.0.1:58081",
            "run_dir": str(WORK), "documents": True,
            **({"capture_dir": str(args.capture_dir.resolve())} if args.capture_dir else {}),
            **({"catalog_matching": True} if args.catalog_matching else {}),
            **({"catalog_retrieval": True} if args.catalog_retrieval else {}),
            "accounts": {
                role: {"username": f"demo-doc-{role.lower()}{suffix}", "password": secrets.token_urlsafe(20)}
                for role in ("ADMIN", "STOCK_MANAGER", "SALES_AGENT", "CUSTOMER")
            },
        }, indent=2), encoding="utf-8")
    if args.seed or args.test_run:
        seed(json.loads(config.read_text(encoding="utf-8"))["accounts"])
    print(f"Recette {BASE_URL}/#documents · comptes fictifs locaux dans {config}")


def seed(accounts):
    sys.path.insert(0, str(ROOT / "backend"))
    from sqlalchemy import create_engine, select, text
    from sqlalchemy.orm import Session

    from app.modules.auth.models import User
    from app.modules.auth.security import hash_password

    engine = create_engine(URL, hide_parameters=True)
    try:
        with Session(engine) as session:
            if session.scalar(text("SELECT current_database()")) != DATABASE:
                raise RuntimeError("Base de démonstration inattendue.")
            for role, account in accounts.items():
                if not session.scalar(select(User.id).where(User.username == account["username"])):
                    session.add(User(username=account["username"], display_name=f"[FICTIF] {role}", role=role,
                                     password_hash=hash_password(account["password"]), is_active=True))
            session.commit()
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
