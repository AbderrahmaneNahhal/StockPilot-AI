"""Bascule locale StockPilot autorisée, avec retour automatique avant écritures."""

import json
import re
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import urlopen

from qualify_postgres import (
    EXTENSIONS, FK, INVENTORY, LOCALE, MEDIA, PSQL, ROOT, SOURCE_PROJECTS,
    backup, check_source, checksum, docker_object, execute, media_hashes,
    media_reader, mounted_volume, output, query, read_denormalized, read_json,
    restore, run, source_container, write_json,
)


PROJECT = SOURCE_PROJECTS["pgvector"]
IMAGE = "pgvector/pgvector@sha256:b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd"
SOURCE_REV = "c3dd31a7f104"
TARGET_REV = "a21e5173b804"
VOLUMES = {"postgres_data": f"{PROJECT}_postgres_data", "product_images": f"{PROJECT}_product_images"}
COMPOSE = ("docker", "compose")
HEALTH = ("/", "/healthz", "/api/v1/health", "/api/v1/ready")
CLIENTS = """SELECT count(*) FROM pg_stat_activity
WHERE backend_type = 'client backend' AND datname = current_database()
AND pid <> pg_backend_pid() AND application_name <> 'stockpilot_phase23_freeze';
"""

ACL = """
SELECT json_build_object(
    'role', current_user,
    'database', (SELECT json_build_array(datname, pg_get_userbyid(datdba), datacl::text)
                 FROM pg_database WHERE datname=current_database()),
    'schema', (SELECT json_build_array(pg_get_userbyid(nspowner), nspacl::text)
               FROM pg_namespace WHERE nspname='public'),
    'roles', (SELECT json_agg(json_build_array(rolname, rolsuper, rolcreaterole, rolcreatedb, rolinherit,
                     rolcanlogin, rolreplication, rolbypassrls, rolconnlimit) ORDER BY rolname COLLATE "C")
              FROM pg_roles WHERE rolname !~ '^pg_'),
    'memberships', (SELECT count(*) FROM pg_auth_members
                    WHERE pg_get_userbyid(roleid) !~ '^pg_' OR pg_get_userbyid(member) !~ '^pg_'),
    'default_acl', (SELECT count(*) FROM pg_default_acl),
    'relations', (SELECT json_agg(json_build_array(relname, pg_get_userbyid(relowner), relacl::text)
                                  ORDER BY relname COLLATE "C")
                  FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind IN ('r','S','v','m','p')),
    'catalog_rw', has_table_privilege('public.products','SELECT')
               AND has_table_privilege('public.products','INSERT')
               AND has_table_privilege('public.products','UPDATE')
               AND has_table_privilege('public.products','DELETE')
);
"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def clock():
    return datetime.now(timezone.utc).isoformat()


def container_id(service):
    candidate = output(*COMPOSE, "ps", "-q", service).decode().strip()
    require(re.fullmatch(r"[a-f0-9]{64}", candidate), f"Conteneur cible {service} introuvable")
    require(
        docker_object("container", candidate)["Config"]["Labels"]["com.docker.compose.project"] == PROJECT,
        "Projet cible inattendu",
    )
    return candidate


def stage(name, callback):
    print(name, flush=True)
    return callback()


@contextmanager
def frozen(postgres):
    require(query(postgres, CLIENTS) == ["0"], "Sessions SQL encore actives sur la source")
    with subprocess.Popen(
        execute(postgres, *PSQL), cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, encoding="utf-8",
    ) as session:
        session.stdin.write(
            "SET application_name = 'stockpilot_phase23_freeze';\n"
            "BEGIN;\nSET LOCAL lock_timeout = '5s';\n"
            "SELECT format('LOCK TABLE %I.%I IN SHARE MODE', schemaname, tablename) "
            "FROM pg_tables WHERE schemaname IN ('public') ORDER BY tablename COLLATE \"C\"\n"
            "\\gexec\nSELECT 'LOCKED';\n"
        )
        session.stdin.flush()
        try:
            require(session.stdout.readline().strip() == "LOCKED", "Gel SQL indisponible")
            require(query(postgres, CLIENTS) == ["0"], "Session SQL extérieure détectée après le gel")
            yield
        finally:
            if session.poll() is None:
                try:
                    session.stdin.write("ROLLBACK;\n")
                    session.stdin.close()
                    session.wait(timeout=10)
                except (OSError, subprocess.TimeoutExpired):
                    session.terminate()


def target_database(postgres, setting):
    database = query(postgres, "SELECT current_database();")[0]
    require(re.fullmatch(r"[a-zA-Z0-9_]+", database), "Identifiant de base inattendu")
    command = f'ALTER DATABASE "{database}" {setting};'
    output(
        "docker", "exec", "-i", postgres, "sh", "-ec",
        'exec psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres',
        input=command.encode(), stderr=subprocess.PIPE,
    )


def verify_database(postgres, manifest, acl, *, migrated):
    require(query(postgres, "SELECT current_setting('server_version_num')::int / 10000;") == ["17"],
            "Version majeure PostgreSQL inattendue")
    locale = read_denormalized(query(postgres, LOCALE))[0]
    require(locale[:5] == manifest["locale"][:5] and locale[5] == locale[6],
            "Localisation ou version de collation incohérente")
    actual = read_denormalized(query(postgres, "BEGIN READ ONLY;\n" + INVENTORY + "ROLLBACK;"))
    expected = manifest["tables"]
    if migrated:
        actual = [row for row in actual if row[0] != "public.alembic_version"]
        expected = [row for row in expected if row[0] != "public.alembic_version"]
    require(actual == expected, "Comptages ou empreintes SQL différents de la sauvegarde")
    fk = read_denormalized(query(postgres, FK))
    require(fk == manifest["foreign_keys"] and all(row[2] for row in fk), "Clés étrangères différentes")
    expected_ext = dict(manifest["extensions"])
    if migrated:
        expected_ext["vector"] = "0.8.7"
    ext = dict(read_denormalized(query(postgres, EXTENSIONS)))
    require(ext == expected_ext and ext.get("pg_trgm") == "1.6", "Extensions incompatibles")
    revision = TARGET_REV if migrated else SOURCE_REV
    require(query(postgres, "SELECT version_num FROM alembic_version;") == [revision],
            "Révision Alembic inattendue")
    require(read_denormalized(query(postgres, ACL))[0] == acl and acl["catalog_rw"],
            "Droits, propriétaires ou ACL différents de la source")
    return locale, ext


def checked_media(reader, expected):
    with subprocess.Popen(reader, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        actual = media_hashes(proc.stdout)
        proc.stdout.read()
        require(proc.wait() == 0 and actual == expected, "Médias différents de la sauvegarde")


def web_health(frontend, backend):
    for port, path in [(frontend, path) for path in HEALTH] + [
        (backend, "/api/v1/health"), (backend, "/api/v1/ready"),
    ]:
        with urlopen(f"http://127.0.0.1:{port}{path}", timeout=10) as response:
            require(response.status == 200, f"Vérification HTTP en échec : {path}")
            if path.endswith("/ready"):
                require(json.load(response)["database"] == "up", "Service SQL indisponible via HTTP")
    try:
        with urlopen(f"http://127.0.0.1:{frontend}/api/v1/products", timeout=10):
            raise ValueError("Catalogue public inattendu")
    except HTTPError as error:
        require(error.code == 401, "Réponse d'authentification inattendue")


def wait_for_web(ports):
    deadline = monotonic() + 90
    while True:
        try:
            web_health(*ports)
            return
        except (OSError, ValueError):
            if monotonic() >= deadline:
                raise
            sleep(1)


def wait_for_postgres(container):
    deadline = monotonic() + 45
    while subprocess.run(
        ("docker", "exec", container, "pg_isready", "-q"),
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode:
        require(monotonic() < deadline, "Le PostgreSQL historique ne redémarre pas")
        sleep(1)


def index_check(postgres):
    sql_path = ROOT / "ai_lab/benchmarks/check_restored_indexes.sql"
    # Le chargement logique a déjà reconstruit les index avec libc cible.
    sql = sql_path.read_text(encoding="utf-8").replace("REINDEX SCHEMA public;", "")
    values = query(postgres, sql)
    require(len(values) == 3 and values[0] == "0" and int(values[1]) > 0 and values[2] == "0",
            "Anomalie amcheck ou index invalide")
    return int(values[1])


def target_restore(folder, manifest, legacy_acl):
    override = folder / "postgres-private.compose.yml"
    with override.open("x", encoding="utf-8") as out:
        out.write("services:\n  postgres:\n    ports: !reset []\n")
    private = (*COMPOSE, "-f", str(ROOT / "docker-compose.yml"), "-f", str(override))
    run(*private, "up", "-d", "--wait", "postgres")
    postgres = container_id("postgres")
    state = docker_object("container", postgres)
    require(state["Config"]["Image"] == IMAGE
            and mounted_volume(state, "/var/lib/postgresql/data") == VOLUMES["postgres_data"]
            and not any(state["NetworkSettings"]["Ports"].values()), "Montage ou publication cible inattendus")
    require(query(postgres, "SELECT count(*) FROM pg_tables WHERE schemaname='public';") == ["0"],
            "La base cible doit être vide")
    require(query(postgres, "SELECT current_user;") == [legacy_acl["role"]], "Propriétaire cible inattendu")
    media_job = (*COMPOSE, "run", "--rm", "--no-deps", "-T", "backend", "sh", "-ec")
    empty = 'test -z "$(ls -A /app/storage/products)"'
    run(*media_job, empty)
    dump, media = folder / "postgres.dump", folder / "product-images.tar"
    for path in (dump, media):
        require(checksum(path) == manifest["files"][path.name], "Empreinte d'archive différente")
    with media.open("rb") as archive:
        expected_media = media_hashes(archive)
    with dump.open("rb") as archive:
        run(*execute(postgres, "pg_restore", "--single-transaction", "--exit-on-error"),
            stdin=archive, stderr=subprocess.PIPE)
    with media.open("rb") as archive:
        run(*media_job, empty + " && exec tar -C /app/storage/products -xf -", stdin=archive)
    media_check = (*media_job, "exec tar -C /app/storage/products -cf - .")
    checked_media(media_check, expected_media)
    verify_database(postgres, manifest, legacy_acl, migrated=False)
    run(*COMPOSE, "run", "--rm", "--no-deps", "-T", "backend", "alembic", "upgrade", "head")
    verify_database(postgres, manifest, legacy_acl, migrated=True)
    indexes = index_check(postgres)
    target_database(postgres, "SET default_transaction_read_only = on")
    return expected_media, indexes


def preserve_check(ports, legacy, manifest, acl, images):
    postgres = container_id("postgres")
    backend = source_container("backend", "pgvector")
    database = docker_object("container", postgres)
    require(mounted_volume(database, "/var/lib/postgresql/data") == VOLUMES["postgres_data"]
            and database["Config"]["Image"] == IMAGE
            and mounted_volume(backend, MEDIA) == VOLUMES["product_images"], "Montages officiels inattendus")
    require(all(not docker_object("container", item["Id"])["State"]["Running"] for item in legacy.values()),
            "Un conteneur historique est encore actif")
    locale, extensions = verify_database(postgres, manifest, acl, migrated=True)
    checked_media(media_reader(backend), images)
    require(query(postgres, "SHOW transaction_read_only;") == ["on"], "Gel SQL perdu")
    web_health(*ports)
    return postgres, locale, extensions


def main():
    config = json.loads(output(*COMPOSE, "config", "--format", "json"))
    require(config["name"] == PROJECT and config["services"]["postgres"]["image"] == IMAGE,
            "Projet Compose officiel inattendu")
    for key, name in VOLUMES.items():
        require(config["volumes"][key]["name"] == name, "Volume manifeste inattendu")
    existing = set(output("docker", "volume", "ls", "-q").decode().splitlines())
    require(not existing.intersection(VOLUMES.values()), "Un volume cible existe déjà")
    docker_object("image", IMAGE)
    legacy = {s: source_container(s) for s in ("postgres", "backend", "frontend")}
    postgres = legacy["postgres"]["Id"]
    require(query(postgres, "SELECT version_num FROM alembic_version;") == [SOURCE_REV],
            "Révision de la pile historique inattendue")
    require(mounted_volume(legacy["postgres"], "/var/lib/postgresql/data") == "stockpilot-ai_postgres_data"
            and mounted_volume(legacy["backend"], MEDIA) == "stockpilot-ai_product_images",
            "Le projet historique n'utilise pas ses volumes attendus")
    ports = tuple(int(config["services"][s]["ports"][0]["published"]) for s in ("frontend", "backend"))
    acl = read_denormalized(query(postgres, ACL))[0]
    require(len(acl["roles"]) == 1 and acl["default_acl"] == acl["memberships"] == 0,
            "Les rôles ont changé depuis la qualification")
    private_files = (ROOT / ".env", ROOT / ".secrets/jwt.key")
    private_sha = {path: checksum(path) for path in private_files}
    journal = {"started": clock(), "legacy_ids": {s: c["Id"] for s, c in legacy.items()}}
    start = monotonic()
    folder = target = None
    writes_may_exist = False
    target_started = False
    try:
        stage("Arrêt du frontend et du backend historiques",
              lambda: run("docker", "stop", legacy["frontend"]["Id"], legacy["backend"]["Id"]))
        with frozen(postgres):
            folder = stage("Gel des tables et sauvegarde privée", lambda: backup(stopped_backend=True))
            manifest = read_json(folder / "manifest.json")
            write_json(folder / "phase23-source-acl.json", acl)
            stage("Restauration de contrôle Alpine sur un volume distinct",
                  lambda: restore(folder, "alpine", 55443, None))
            check_source(folder, stopped_backend=True)
            require(query(postgres, CLIENTS) == ["0"], "Des connexions SQL externes sont apparues")
            run("docker", "stop", postgres, stdout=subprocess.DEVNULL)
        target_started = True
        images, indexes = stage("Restauration et migration du projet officiel",
                                lambda: target_restore(folder, manifest, acl))
        stage("Démarrage normal sur les ports habituels, avec gel SQL",
              lambda: run(*COMPOSE, "up", "-d", "--wait"))
        target, locale, extensions = preserve_check(ports, legacy, manifest, acl, images)
        probe = (ROOT / "scripts/verify_phase23_app.py").read_bytes()
        validated = output(*COMPOSE, "exec", "-T", "backend", "python", "-", input=probe,
                           stderr=subprocess.PIPE)
        journal["probe"] = json.loads(validated)
        stage("Redémarrage contrôlé avec les écritures toujours gelées",
              lambda: run(*COMPOSE, "stop", "frontend", "backend", "postgres"))
        run(*COMPOSE, "up", "-d", "--wait")
        target, locale, extensions = preserve_check(ports, legacy, manifest, acl, images)
        require(all(checksum(path) == sha for path, sha in private_sha.items()), "Secret local modifié")
        journal.update({
            "release_gate": clock(), "indexes": indexes, "locale": locale, "extensions": extensions,
            "tables": len(manifest["tables"]), "foreign_keys": len(manifest["foreign_keys"]),
            "media": len(images), "postgres": query(target, "SHOW server_version;")[0],
        })
        write_json(folder / "phase23-release-gate.json", journal)
        writes_may_exist = True
        stage("Levée du gel et renouvellement des connexions applicatives",
              lambda: target_database(target, "RESET default_transaction_read_only"))
        run(*COMPOSE, "restart", "backend")
        run(*COMPOSE, "up", "-d", "--wait")
        web_health(*ports)
        require(query(target, "SHOW transaction_read_only;") == ["off"], "Écritures encore gelées")
        check = (
            b"from sqlalchemy import text\nfrom app.db.session import get_engine\n"
            b"with get_engine().connect() as connection:\n"
            b"    assert connection.scalar(text('SHOW transaction_read_only')) == 'off'\n"
        )
        run(*COMPOSE, "exec", "-T", "backend", "python", "-", input=check, stderr=subprocess.PIPE)
        journal.update({"result": "go", "resumed": clock(), "downtime_seconds": round(monotonic() - start, 2)})
        print(json.dumps(journal, ensure_ascii=False, indent=2))
    except (Exception, KeyboardInterrupt) as error:
        journal["failure"] = type(error).__name__
        if isinstance(error, ValueError):
            journal["reason"] = str(error)
        if isinstance(error, subprocess.CalledProcessError) and error.stderr and folder:
            (folder / "phase23-failure.private.log").write_bytes(error.stderr)
        if writes_may_exist:
            journal["result"] = "freeze_after_release"
            run(*COMPOSE, "stop", "frontend", "backend")
            target_database(target, "SET default_transaction_read_only = on")
            run(*COMPOSE, "stop", "postgres")
        else:
            journal["result"] = "rollback_before_release"
            if target_started:
                run(*COMPOSE, "stop", "frontend", "backend", "postgres")
            run("docker", "start", legacy["postgres"]["Id"], stdout=subprocess.DEVNULL)
            wait_for_postgres(legacy["postgres"]["Id"])
            for service in ("backend", "frontend"):
                run("docker", "start", legacy[service]["Id"], stdout=subprocess.DEVNULL)
            wait_for_web(ports)
            if folder:
                check_source(folder)
            run("docker", "exec", legacy["backend"]["Id"], "python", "-m", "app.cli", "reconcile-stock")
        raise
    finally:
        if folder:
            write_json(folder / "phase23-result.json", journal)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        detail = f" : {error}" if type(error) is ValueError else ""
        sys.exit(f"Bascule interrompue ({type(error).__name__}){detail}")
