"""Recette isolée Chromium : aucune modification de la base principale, aucun reset."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.modules.auth.models import User, AuthSession
from app.modules.auth.security import hash_password


def snapshot(engine):
    result = {}
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
        tables = connection.scalars(
            text("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
        ).all()
        for table in tables:
            rows = connection.scalars(
                text('SELECT to_jsonb(t)::text FROM "' + table + '" t ORDER BY to_jsonb(t)::text')
            ).all()
            result[table] = {
                "count": len(rows),
                "digest": hashlib.sha256("\n".join(rows).encode()).hexdigest(),
            }
    return result


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main_images():
    command = "import hashlib,json; from pathlib import Path; print(json.dumps({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in Path('/app/storage/products').glob('*.jpg')}))"
    result = subprocess.run(
        ["docker", "compose", "exec", "-T", "backend", "python", "-c", command],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return json.loads(result.stdout)


def wait_http(url, process):
    for _ in range(120):
        if process.poll() is not None:
            raise RuntimeError(
                "Un service de recette a quitté prématurément ; consulter ses journaux ignorés."
            )
        try:
            with urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError("Service de recette indisponible.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase2c1", action="store_true", help="Utiliser uniquement le serveur PostgreSQL de recette 2C.1.")
    parser.add_argument(
        "--serve-only",
        action="store_true",
        help="Conserver les services jusqu’au fichier stop.flag du dossier de résultat",
    )
    args = parser.parse_args()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S") + "_" + secrets.token_hex(4)
    destination = ROOT / ".cache/e2e" / run_id
    destination.mkdir(parents=True)
    fixtures = ROOT / ".cache/phase1c-fixtures"
    if not all(
        (fixtures / (kind + "-fictif." + extension)).exists()
        for kind in ("customers", "suppliers", "products", "stock-initial")
        for extension in ("csv", "xlsx")
    ):
        subprocess.run(
            [sys.executable, str(ROOT / "scripts/generate_stock_fixtures.py")], check=True
        )
    with (fixtures / "products-fictif.csv").open(encoding="utf-8-sig", newline="") as source:
        content = source.read()
        rows = list(
            csv.reader(
                content.splitlines(),
                delimiter=csv.Sniffer().sniff(content.splitlines()[0], delimiters=",;").delimiter,
            )
        )
    invalid = rows[1].copy()
    invalid[0] = "E2E-ERR-001"
    invalid[rows[0].index("Conditionnements JSON")] = "[]"
    with (destination / "products-invalid.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as target:
        csv.writer(target, delimiter=";").writerows([rows[0], invalid, invalid])
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/review_e2e_templates.py"), str(destination)],
        check=True,
    )
    if args.phase2c1:
        from phase2c1_recipe import BUSINESS_DB, connect, url

        with connect(BUSINESS_DB):
            base_url = url(BUSINESS_DB, "admin")
    else:
        base_url = make_url(get_settings().database_url.get_secret_value())
    if base_url.host == "localhost":
        base_url = base_url.set(host="127.0.0.1")
    main_engine = create_engine(base_url, hide_parameters=True)
    before = snapshot(main_engine)
    images_before = None if args.phase2c1 else main_images()
    (destination / "main-before.private.json").write_text(json.dumps(before), encoding="utf-8")
    env_digest = None if args.phase2c1 else hashlib.sha256((ROOT / ".env").read_bytes()).hexdigest()
    key_digest = None if args.phase2c1 else hashlib.sha256((ROOT / ".secrets/jwt.key").read_bytes()).hexdigest()
    database = "stockpilot_e2e_" + run_id + "_test"
    assert (
        database.startswith("stockpilot_e2e_") and database.endswith("_test") and len(database) < 63
    )
    maintenance = create_engine(
        base_url.set(database="postgres"), hide_parameters=True, isolation_level="AUTOCOMMIT"
    )
    with maintenance.connect() as connection:
        if args.phase2c1 and connection.execute(text("SELECT current_user")).scalar_one() != base_url.username:
            raise RuntimeError("Serveur de recette 2C.1 inattendu.")
        connection.execute(text('CREATE DATABASE "' + database + '"'))
    maintenance.dispose()
    target_url = base_url.set(database=database)
    api_port, web_port = free_port(), free_port()
    while web_port == api_port:
        web_port = free_port()
    accounts = {
        role: {
            "username": "e2e." + role.lower() + "." + secrets.token_hex(4),
            "password": secrets.token_urlsafe(30),
        }
        for role in ("ADMIN", "STOCK_MANAGER", "SALES_AGENT", "CUSTOMER")
    }
    env = {
        **os.environ,
        "PYTHONIOENCODING": "utf-8",
        "DATABASE_URL": target_url.render_as_string(hide_password=False),
        "APP_ENV": "test",
        "DOCUMENTS_MODE": "disabled",
        "CATALOG_ENCODER_URL": "",
        "JWT_SECRET": secrets.token_urlsafe(64),
        "CORS_ORIGINS": json.dumps([f"http://127.0.0.1:{web_port}"]),
        "MEDIA_ROOT": str(destination / "images"),
        "FRONTEND_PORT": str(web_port),
        "API_PROXY_TARGET": f"http://127.0.0.1:{api_port}",
        "PLAYWRIGHT_BROWSERS_PATH": str(ROOT / ".cache/playwright"),
    }
    settings = {
        "run_id": run_id,
        "run_dir": str(destination),
        "base_url": f"http://127.0.0.1:{web_port}",
        "api_url": f"http://127.0.0.1:{api_port}",
        "database_url": env["DATABASE_URL"],
        "database": database,
        "accounts": accounts,
        "python": sys.executable,
    }
    private = destination / "private.json"
    private.write_text(json.dumps(settings), encoding="utf-8")
    env["STOCKPILOT_E2E_CONFIG"] = str(private)
    env.pop("STOCKPILOT_E2E_START", None)
    (ROOT / ".cache/e2e/last-run.json").write_text(
        json.dumps({"run_dir": str(destination), "config": str(private)}), encoding="utf-8"
    )
    with (destination / "migration.log").open("w", encoding="utf-8") as log:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=ROOT / "backend",
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
        )
    engine = create_engine(target_url, hide_parameters=True)
    with Session(engine) as session:
        for role, account in accounts.items():
            user = User(
                username=account["username"],
                display_name="[FICTIF E2E] " + role,
                role=role,
                password_hash=hash_password(account["password"]),
                is_active=True,
            )
            session.add(user)
            session.flush()
            account["id"] = str(user.id)
        session.commit()
    private.write_text(json.dumps(settings), encoding="utf-8")
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js requis.")
    processes = []
    logs = []
    exit_code = 0
    try:
        for name, command, cwd in [
            (
                "backend",
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(api_port),
                    "--no-access-log",
                ],
                ROOT / "backend",
            ),
            (
                "frontend",
                [
                    node,
                    str(ROOT / "frontend/node_modules/vite/bin/vite.js"),
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(web_port),
                    "--strictPort",
                ],
                ROOT / "frontend",
            ),
        ]:
            log = (destination / (name + ".log")).open("w", encoding="utf-8")
            logs.append(log)
            processes.append(
                subprocess.Popen(
                    command,
                    cwd=cwd,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
            )
        wait_http(settings["api_url"] + "/api/v1/ready", processes[0])
        wait_http(settings["base_url"], processes[1])
        print("Recette isolée prête : " + str(destination), flush=True)
        if args.serve_only:
            while not (destination / "stop.flag").exists():
                time.sleep(1)
        else:
            exit_code = subprocess.run(
                [
                    node,
                    str(ROOT / "frontend/node_modules/@playwright/test/cli.js"),
                    "test",
                    "--config=playwright.config.mjs",
                ],
                cwd=ROOT / "frontend",
                env=env,
            ).returncode
            if exit_code == 0:
                with (destination / "documents-verification.log").open(
                    "w", encoding="utf-8"
                ) as log:
                    exit_code = subprocess.run(
                        [
                            sys.executable,
                            str(ROOT / "scripts/verify_e2e_documents.py"),
                            str(destination),
                        ],
                        stdout=log,
                        stderr=subprocess.STDOUT,
                    ).returncode
    finally:
        for command, filename in [
            ([sys.executable, "-m", "app.cli", "reconcile-stock"], "reconcile-cli.txt"),
            ([sys.executable, "-m", "alembic", "current"], "alembic-current.txt"),
            ([sys.executable, "-m", "alembic", "check"], "alembic-check.txt"),
        ]:
            with (destination / filename).open("w", encoding="utf-8") as log:
                checked = subprocess.run(
                    command, cwd=ROOT / "backend", env=env, stdout=log, stderr=subprocess.STDOUT
                )
                if checked.returncode:
                    exit_code = 1
        for process in reversed(processes):
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        for log in logs:
            log.close()
        with Session(engine) as session:
            ids = []
            for user in session.scalars(select(User)):
                if user.username in {a["username"] for a in accounts.values()}:
                    user.is_active = False
                    ids.append(user.id)
            for auth in session.scalars(select(AuthSession).where(AuthSession.user_id.in_(ids))):
                auth.revoked = True
            session.commit()
        after = snapshot(main_engine)
        report = {
            table: {
                "before": item["count"],
                "after": after.get(table, {}).get("count"),
                "unchanged": after.get(table) == item,
            }
            for table, item in before.items()
        }
        unchanged = before == after
        preservation = {
            ("recipe_reference_database_unchanged" if args.phase2c1 else "main_database_unchanged"): unchanged,
            "tables": report,
            "qa_accounts_disabled": True,
            "qa_sessions_revoked": True,
            "database_retained": database,
        }
        if not args.phase2c1:
            preservation.update(
                main_images_unchanged=images_before == main_images(),
                env_unchanged=env_digest == hashlib.sha256((ROOT / ".env").read_bytes()).hexdigest(),
                jwt_key_unchanged=key_digest == hashlib.sha256((ROOT / ".secrets/jwt.key").read_bytes()).hexdigest(),
            )
        (destination / "preservation.json").write_text(
            json.dumps(preservation, indent=2), encoding="utf-8"
        )
        engine.dispose()
        main_engine.dispose()
        print(json.dumps({k: v for k, v in preservation.items() if k != "tables"}), flush=True)
        if not unchanged or any(preservation.get(key) is False for key in (
            "env_unchanged", "jwt_key_unchanged", "main_images_unchanged",
        )):
            exit_code = 1
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
