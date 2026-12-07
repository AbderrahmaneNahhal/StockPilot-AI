"""Démarre ou contrôle uniquement les copies privées créées par qualify_postgres.py."""

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import urlopen

from qualify_postgres import (
    BACKUPS, DATABASE, EXTENSIONS, FK, INVENTORY, LOCALE, MEDIA, ROLE, ROOT,
    checksum, compose_command, docker_object, media_hashes, mounted_volume, output, query,
    read_denormalized, read_json, run, write_json,
)


BASELINE = "c3dd31a7f104"
VECTOR = "a21e5173b804"
FIXTURE_DB = "stockpilot_recipe_test"
VIEWER = "recette_phase22"
OVERLAY = ROOT / "ai_lab/configs/postgres-rehearsal.compose.yml"
SUFFIX = "recipe_media"

PERMISSIONS = """
SELECT json_build_object(
    'login', rolcanlogin, 'superuser', rolsuper, 'createdb', rolcreatedb,
    'createrole', rolcreaterole, 'database_owner', datdba = r.oid,
    'connect', has_database_privilege(current_database(), 'CONNECT'),
    'schema_usage', has_schema_privilege('public', 'USAGE'),
    'schema_create', has_schema_privilege('public', 'CREATE'),
    'owned_tables', (SELECT count(*) FROM pg_class WHERE relnamespace = 'public'::regnamespace
                     AND relkind = 'r' AND relowner = r.oid),
    'explicit_public_relation_acls', (SELECT count(*) FROM pg_class
                  WHERE relnamespace = 'public'::regnamespace AND relacl IS NOT NULL),
    'custom_default_acls', (SELECT count(*) FROM pg_default_acl),
    'catalog_read_write', has_table_privilege('public.products', 'SELECT')
        AND has_table_privilege('public.products', 'INSERT')
        AND has_table_privilege('public.products', 'UPDATE')
        AND has_table_privilege('public.products', 'DELETE')
) FROM pg_roles r JOIN pg_database d ON d.datname = current_database()
WHERE r.rolname = current_user;
"""


def managed_clone(folder, target):
    clone = read_json(folder / f"{target}-connection.json")
    project = f"stockpilot-qual-{folder.name}-{target}"
    inspection = docker_object("container", clone["container"])
    labels = inspection["Config"]["Labels"]
    if (clone["project"] != project or labels["com.docker.compose.project"] != project
            or labels["com.docker.compose.service"] != "postgres"
            or mounted_volume(inspection, "/var/lib/postgresql/data") != f"{project}_postgres"):
        raise ValueError("Le service PostgreSQL ne correspond pas au clone")
    return clone


def verify(folder, target, clone):
    manifest = read_json(folder / "manifest.json")
    container = clone["container"]
    revision = VECTOR if target == "vector" else BASELINE
    if query(container, "SELECT version_num FROM alembic_version;") != [revision]:
        raise ValueError("Révision de qualification inattendue")
    tables = read_denormalized(query(container, "BEGIN READ ONLY;\n" + INVENTORY + "ROLLBACK;"))
    data_tables = [row for row in tables if row[0] != "public.alembic_version"]
    expected = [row for row in manifest["tables"] if row[0] != "public.alembic_version"]
    constraints = read_denormalized(query(container, FK))
    if data_tables != expected or constraints != manifest["foreign_keys"]:
        raise ValueError("Données ou contraintes différentes de la sauvegarde")
    versions = dict(read_denormalized(query(container, EXTENSIONS)))
    expected_extensions = dict(manifest["extensions"])
    if target == "vector":
        expected_extensions["vector"] = "0.8.7"
    if versions != expected_extensions:
        raise ValueError("Versions d'extension inattendues")
    permissions = read_denormalized(query(container, PERMISSIONS))[0]
    if (permissions["owned_tables"] != len(tables)
            or permissions["explicit_public_relation_acls"] or permissions["custom_default_acls"]
            or not all(permissions[key] for key in (
                "login", "superuser", "createdb", "createrole", "database_owner",
                "connect", "schema_usage", "schema_create", "catalog_read_write",
            ))):
        raise ValueError("Droits restaurés différents du profil qualifié à rôle unique")

    media_volume = f"{clone['project']}_media"
    path = folder / "product-images.tar"
    for archive in (path, folder / "postgres.dump"):
        if checksum(archive) != manifest["files"][archive.name]:
            raise ValueError("Une empreinte de sauvegarde ne correspond plus au manifeste")
    with path.open("rb") as archive:
        expected_media = media_hashes(archive)
    command = (
        "docker", "run", "--rm", "--network", "none", "--mount",
        f"type=volume,source={media_volume},target={MEDIA},readonly", manifest["backend_image"],
        "tar", "-C", MEDIA, "-cf", "-", ".",
    )
    docker_object("volume", media_volume)
    with subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE) as proc:
        actual_media = media_hashes(proc.stdout)
        proc.stdout.read()
        if proc.wait() or actual_media != expected_media:
            raise ValueError("Médias de la copie différents de la sauvegarde")
    invalid = query(container, "SELECT count(*) FROM pg_index i JOIN pg_class c "
                    "ON c.oid=i.indexrelid WHERE c.relnamespace='public'::regnamespace AND NOT i.indisvalid;")
    if invalid != ["0"]:
        raise ValueError("Index invalides détectés")
    print(json.dumps({
        "postgres": query(container, "SHOW server_version;")[0],
        "locale": read_denormalized(query(container, LOCALE))[0],
        "revision": revision, "extensions": versions, "tables": len(tables),
        "foreign_keys": len(constraints), "media": len(actual_media), "invalid_indexes": 0,
        "permissions": permissions,
    }, ensure_ascii=False, indent=2))


def stop(clone):
    project = clone["project"]
    services = output("docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={project}").decode().splitlines()
    for service in ("frontend", "backend"):
        for container in services:
            candidate = docker_object("container", container)
            if candidate["Config"]["Labels"]["com.docker.compose.service"] == service:
                run("docker", "stop", container, stdout=subprocess.DEVNULL)


def start(folder, target, clone, mode, frontend_port, backend_port):
    if len({frontend_port, backend_port, clone["port"]}) != 3:
        raise ValueError("Ports de qualification distincts requis")
    if min(frontend_port, backend_port) < 1024 or max(frontend_port, backend_port) > 65535:
        raise ValueError("Ports de qualification invalides")
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise ValueError("Compiler le frontend avant de démarrer la recette")
    verify(folder, target, clone)

    fixtures = mode == "fixtures"
    database = FIXTURE_DB if fixtures else DATABASE
    volume = f"{clone['project']}_{SUFFIX if fixtures else 'media'}"
    manifest = read_json(folder / "manifest.json")
    dsn = f"postgresql+psycopg://{ROLE}:{clone['password']}@postgres:5432/{database}"
    env = {
        **os.environ,
        "PHASE21_IMAGE": clone["image"], "PHASE21_PORT": str(clone["port"]),
        "PHASE21_PASSWORD": clone["password"],
        "PHASE22_FRONTEND_PORT": str(frontend_port), "PHASE22_BACKEND_PORT": str(backend_port),
        "PHASE22_BACKEND_IMAGE": manifest["backend_image"], "PHASE22_FRONTEND_IMAGE": "stockpilot-ai-frontend",
        "PHASE22_REVISION": VECTOR if target == "vector" else BASELINE,
        "PHASE22_DATABASE_URL": dsn,
        "PHASE22_JWT": secrets.token_urlsafe(64),
        "PHASE22_MEDIA_VOLUME": volume, "PHASE22_MEDIA_MODE": "rw" if fixtures else "ro",
    }
    compose = (*compose_command(clone["project"]), "-f", str(OVERLAY))
    run(*compose, "config", "--quiet", env=env)
    if fixtures:
        if not query(clone["container"], f"SELECT 1 FROM pg_database WHERE datname='{FIXTURE_DB}';"):
            run("docker", "exec", clone["container"], "createdb", "-U", ROLE, FIXTURE_DB)
        database_url = dsn.replace("@postgres:5432/", f"@127.0.0.1:{clone['port']}/")
        alembic = ROOT / "backend/.venv/Scripts/alembic.exe"
        revision = VECTOR if target == "vector" else BASELINE
        run(str(alembic), "-c", "backend/alembic.ini", "upgrade", revision,
            env={**env, "DATABASE_URL": database_url})
        run("docker", "volume", "create", volume, stdout=subprocess.DEVNULL)
    else:
        # Le moteur applicatif définit ses propres options libpq. La valeur de
        # lecture seule doit donc être fixée sur la base restaurée du clone.
        run("docker", "exec", "-i", clone["container"], "psql", "-X", "-v", "ON_ERROR_STOP=1",
            "-U", ROLE, "-d", "postgres", input=(
                f"ALTER DATABASE {DATABASE} SET default_transaction_read_only = on;\n"
            ).encode(), stdout=subprocess.DEVNULL)

    # Le PostgreSQL déjà restauré est conservé tel quel.
    run(*compose, "up", "-d", "--no-deps", "--wait", "--wait-timeout", "90", "backend", "frontend", env=env)
    root_url = f"http://127.0.0.1:{frontend_port}"
    for path in ("/", "/healthz", "/api/v1/ready"):
        with urlopen(root_url + path, timeout=10) as response:
            if path.endswith("/ready") and json.load(response).get("database") != "up":
                raise ValueError("PostgreSQL indisponible via le proxy")
    try:
        with urlopen(root_url + "/api/v1/products", timeout=10):
            raise ValueError("Catalogue accessible sans authentification")
    except HTTPError as error:
        if error.code != 401:
            raise

    if fixtures:
        access = folder / f"phase22-{target}-access.json"
        if not access.exists():
            write_json(access, {"username": VIEWER, "password": secrets.token_urlsafe(29)})
        credentials = read_json(access)
        samples = json.loads((ROOT / "backend/tests/fixtures/catalog_phase22.json").read_text(encoding="utf-8"))
        seed = (ROOT / "scripts/seed_phase22.py").read_text(encoding="utf-8")
        seed += f"\nseed({samples!r}, {credentials['username']!r}, {credentials['password']!r})\n"
        run(*compose, "exec", "-T", "backend", "python", "-", input=seed.encode(), env=env,
            stderr=subprocess.PIPE)
        print(f"Identifiants locaux protégés : {access.relative_to(ROOT)}")
    else:
        probe = (
            "from sqlalchemy import text\n"
            "from app.db.session import get_engine\n"
            "with get_engine().connect() as connection:\n"
            "    assert connection.scalar(text('SELECT current_database()')) == 'stockpilot_restore'\n"
            "    assert connection.scalar(text('SHOW transaction_read_only')) == 'on'\n"
            "print('Connexion de recette en lecture seule confirmée')\n"
        )
        run(*compose, "exec", "-T", "backend", "python", "-", input=probe.encode(), env=env)
        run(*compose, "exec", "-T", "backend", "python", "-m", "app.cli", "reconcile-stock", env=env)
    print(f"Recette {target} / {mode} : {root_url} (API directe sur le port {backend_port})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "start", "stop"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--target", required=True, choices=("alpine", "vector"))
    parser.add_argument("--mode", choices=("restored", "fixtures"), default="restored")
    parser.add_argument("--frontend-port", type=int, default=55172)
    parser.add_argument("--backend-port", type=int, default=58022)
    args = parser.parse_args()
    folder = args.folder.resolve(strict=True)
    if folder.parent != BACKUPS.resolve() or not re.fullmatch(r"phase21-[a-z0-9-]+", folder.name):
        raise ValueError("Dossier de sauvegarde de qualification requis")
    clone = managed_clone(folder, args.target)
    if args.action == "verify":
        verify(folder, args.target, clone)
    elif args.action == "start":
        start(folder, args.target, clone, args.mode, args.frontend_port, args.backend_port)
    else:
        stop(clone)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        # Les données et identifiants de recette ne doivent pas finir dans la sortie.
        sys.exit(f"Recette interrompue ({type(error).__name__})"
                 + (f" : {error}" if type(error) is ValueError else ""))
