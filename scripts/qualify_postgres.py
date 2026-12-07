"""Sauvegarde en lecture seule et restauration StockPilot dans des projets Compose dédiés."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tarfile
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[1]
BACKUPS = ROOT / "data" / "backups"
COMPOSE = ROOT / "ai_lab" / "configs" / "postgres.compose.yml"
SOURCE_PROJECTS = {"alpine": "stockpilot-ai", "pgvector": "stockpilot-ai-pgvector"}
DATABASE = "stockpilot_restore"
ROLE = "stockpilot_qual"
MEDIA = "/app/storage/products"
DB_ENV = 'exec "$@" -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

INVENTORY = """
SET LOCAL TIME ZONE 'UTC';
SET LOCAL extra_float_digits = 3;
SELECT format(
    $query$SELECT json_build_array(%L, count(*),
        encode(sha256(convert_to(coalesce(string_agg(row_hash, '' ORDER BY row_hash COLLATE "C"), ''), 'UTF8')), 'hex'))
        FROM (SELECT encode(sha256(convert_to(to_jsonb(t)::text, 'UTF8')), 'hex') AS row_hash
              FROM %I.%I AS t) AS hashes$query$,
    schemaname || '.' || tablename, schemaname, tablename)
FROM pg_tables
WHERE schemaname NOT IN ('pg_catalog', 'information_schema')
ORDER BY schemaname COLLATE "C", tablename COLLATE "C"
\\gexec
"""
FK = """
SELECT json_build_array(conrelid::regclass::text, conname, convalidated, pg_get_constraintdef(oid))
FROM pg_constraint WHERE contype = 'f'
ORDER BY conrelid::regclass::text COLLATE "C", conname COLLATE "C";
"""
LOCALE = """
SELECT json_build_array(pg_encoding_to_char(encoding), datlocprovider, datcollate, datctype,
                        datlocale, datcollversion, pg_database_collation_actual_version(oid))
FROM pg_database WHERE datname = current_database();
"""
EXTENSIONS = "SELECT json_build_array(extname, extversion) FROM pg_extension ORDER BY extname;"
PSQL = ("psql", "-qAtX", "-v", "ON_ERROR_STOP=1", "-P", "pager=off")


def run(*args, **kwargs):
    return subprocess.run(args, cwd=ROOT, check=True, **kwargs)


def output(*args, **kwargs):
    return run(*args, stdout=subprocess.PIPE, **kwargs).stdout


def docker_object(kind, name):
    return json.loads(output("docker", kind, "inspect", name))[0]


def execute(container, *args):
    return ("docker", "exec", "-i", container, "sh", "-ec", DB_ENV, "phase21", *args)


def query(container, sql):
    return output(
        *execute(container, *PSQL), input=sql.encode("utf-8"), stderr=subprocess.PIPE,
    ).decode("utf-8").splitlines()


def read_denormalized(out):
    return [json.loads(line) for line in out]


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def media_hashes(stream):
    samples = {}
    with tarfile.open(fileobj=stream, mode="r|*") as archive:
        for member in archive:
            if member.isdir() and member.name == ".":
                continue
            name = member.name.removeprefix("./")
            if not member.isfile() or not re.fullmatch(r"[a-f0-9]{32}\.jpg", name):
                raise ValueError("Archive média : entrée inattendue à inspecter en privé")
            if name in samples:
                raise ValueError("Archive média : entrée dupliquée")
            digest = hashlib.sha256()
            with archive.extractfile(member) as image:
                for chunk in iter(lambda: image.read(1024 * 1024), b""):
                    digest.update(chunk)
            samples[name] = digest.hexdigest()
    return samples


def protect_directory(folder):
    folder.mkdir(mode=0o700)
    if os.name != "nt":
        return
    # Poser les droits avant de créer le premier fichier sensible. Le dossier parent
    # préexistant ne reçoit aucune modification de droits.
    command = r"""
$ErrorActionPreference = 'Stop'
$folder = $env:STOCKPILOT_BACKUP_DIR
$principal = [Security.Principal.WindowsIdentity]::GetCurrent().User
$system = [Security.Principal.SecurityIdentifier]::new('S-1-5-18')
$acl = [Security.AccessControl.DirectorySecurity]::new()
$acl.SetAccessRuleProtection($true, $false)
foreach ($sid in @($principal, $system)) {
    $rule = [Security.AccessControl.FileSystemAccessRule]::new(
        $sid, 'FullControl', 'ContainerInherit, ObjectInherit', 'None', 'Allow')
    $acl.AddAccessRule($rule)
}
Set-Acl -LiteralPath $folder -AclObject $acl
$actual = Get-Acl -LiteralPath $folder
if (!$actual.AreAccessRulesProtected -or $actual.Access.Count -ne 2) {
    throw 'ACL privée non confirmée'
}
"""
    run("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command,
        env={**os.environ, "STOCKPILOT_BACKUP_DIR": str(folder)})


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def source_container(service, source="alpine", *, stopped_ok=False):
    project = SOURCE_PROJECTS[source]
    selection = ("--all",) if stopped_ok else ("--status", "running")
    container = output(
        "docker", "compose", "-p", project, "-f", str(ROOT / "docker-compose.yml"),
        "ps", *selection, "-q", service,
    ).decode().strip()
    if not re.fullmatch(r"[a-f0-9]{64}", container):
        raise ValueError(f"Source {service} indisponible ou ambiguë")
    inspection = docker_object("container", container)
    labels = inspection["Config"]["Labels"]
    if labels.get("com.docker.compose.project") != project or labels.get("com.docker.compose.service") != service:
        raise ValueError(f"Service source inattendu : {service}")
    return inspection


def mounted_volume(container, path):
    return next(
        mount["Name"] for mount in container["Mounts"]
        if mount["Destination"] == path and mount["Type"] == "volume"
    )


def media_reader(backend):
    volume = mounted_volume(backend, MEDIA)
    return (
        "docker", "run", "--rm", "--network", "none", "--mount",
        f"type=volume,source={volume},target={MEDIA},readonly",
        backend["Image"], "tar", "-C", MEDIA, "-cf", "-", ".",
    )


def snapshot_dump(postgres, destination):
    with subprocess.Popen(
        execute(postgres, *PSQL), cwd=ROOT,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8",
    ) as session:
        try:
            session.stdin.write(
                "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n"
                "SET LOCAL statement_timeout = '120s';\n"
                "SELECT pg_export_snapshot();\n"
            )
            session.stdin.flush()
            snapshot = session.stdout.readline().strip()
            if not re.fullmatch(r"[A-Fa-f0-9-]+", snapshot):
                raise ValueError("Snapshot PostgreSQL indisponible")
            with destination.open("xb") as archive:
                run(*execute(postgres, "pg_dump", "--format=custom", "--lock-wait-timeout=5s",
                             f"--snapshot={snapshot}"), stdout=archive, stderr=subprocess.PIPE, timeout=180)
            session.stdin.write(
                INVENTORY + "SELECT to_json(image_key) FROM products WHERE image_key IS NOT NULL;\n"
                "ROLLBACK;\n"
            )
            session.stdin.close()
            result = read_denormalized(session.stdout.read().splitlines())
            if session.wait():
                raise ValueError("Inventaire du snapshot invalide")
            return [row for row in result if isinstance(row, list)], {
                row for row in result if isinstance(row, str)
            }
        finally:
            if session.poll() is None:
                session.terminate()


def backup(source_kind="alpine", *, stopped_backend=False):
    source = source_container("postgres", source_kind)
    backend = source_container("backend", source_kind, stopped_ok=stopped_backend)
    postgres = source["Id"]
    media = media_reader(backend)
    BACKUPS.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%Sz").lower()
    folder = BACKUPS / f"phase21-{stamp}-{secrets.token_hex(2)}"
    protect_directory(folder)
    dump = folder / "postgres.dump"
    images = folder / "product-images.tar"
    print(f"Sauvegarde privée : {folder.relative_to(ROOT)}", flush=True)
    with images.open("xb") as archive:
        run(*media, stdout=archive, timeout=120)
    with images.open("rb") as archive:
        archived = media_hashes(archive)
    tables, references = snapshot_dump(postgres, dump)
    with subprocess.Popen(media, cwd=ROOT, stdout=subprocess.PIPE) as process:
        after = media_hashes(process.stdout)
        process.stdout.read()
        if process.wait():
            raise ValueError("Seconde lecture du volume média échouée")
    if archived != after or not references <= set(archived):
        raise ValueError("Médias modifiés ou références manquantes : sauvegarde à refaire au calme")
    image = docker_object("image", source["Image"])
    source_info = {
        "source": source_kind,
        "image": image["Id"],
        "digests": image.get("RepoDigests", []),
        "database_volume": mounted_volume(source, "/var/lib/postgresql/data"),
        "media_volume": mounted_volume(backend, MEDIA),
        "backend_image": backend["Image"],
        "postgres": query(postgres, "SHOW server_version;")[0],
        "migration": query(postgres, "SELECT version_num FROM alembic_version;"),
        "locale": read_denormalized(query(postgres, LOCALE))[0],
        "extensions": read_denormalized(query(postgres, EXTENSIONS)),
        "foreign_keys": read_denormalized(query(postgres, FK)),
        "tables": tables,
        "files": {path.name: checksum(path) for path in (dump, images)},
    }
    write_json(folder / "manifest.json", source_info)
    print(f"Sauvegarde créée : {len(tables)} tables, {len(archived)} fichiers, "
          f"{len(references)} médias référencés, {dump.stat().st_size} octets PostgreSQL")
    return folder


def compose_command(project):
    return ("docker", "compose", "-p", project, "--env-file", os.devnull, "-f", str(COMPOSE))


def check_source(folder, *, stopped_backend=False):
    data = read_json(folder / "manifest.json")
    source_kind = data.get("source", "alpine")
    source = source_container("postgres", source_kind)
    backend = source_container("backend", source_kind, stopped_ok=stopped_backend)
    postgres = source["Id"]
    if (source["Image"] != data["image"]
            or mounted_volume(source, "/var/lib/postgresql/data") != data["database_volume"]
            or mounted_volume(backend, MEDIA) != data["media_volume"]):
        raise ValueError("L'image ou les montages de la source ont changé")
    tables = read_denormalized(query(
        postgres, "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n" + INVENTORY + "ROLLBACK;",
    ))
    if tables != data["tables"] or read_denormalized(query(postgres, FK)) != data["foreign_keys"]:
        raise ValueError("Les données ou contraintes de la source diffèrent du snapshot")
    if (query(postgres, "SELECT version_num FROM alembic_version;") != data["migration"]
            or read_denormalized(query(postgres, EXTENSIONS)) != data["extensions"]):
        raise ValueError("La révision ou les extensions de la source ont changé")
    archive_path = folder / "product-images.tar"
    if checksum(archive_path) != data["files"][archive_path.name]:
        raise ValueError("Empreinte de sauvegarde média différente du manifeste")
    with archive_path.open("rb") as archive:
        archived = media_hashes(archive)
    with subprocess.Popen(media_reader(backend), cwd=ROOT, stdout=subprocess.PIPE) as process:
        actual = media_hashes(process.stdout)
        process.stdout.read()
        if process.wait() or archived != actual:
            raise ValueError("Le volume média de la source diffère de l'archive")
    print(f"Source conforme au snapshot : même image, volumes, révision, extensions, "
          f"{len(tables)} tables, {len(actual)} fichier(s) média")


def restore(folder, target, port, vector_image):
    data = read_json(folder / "manifest.json")
    source_has_vector = any(row[0] == "vector" for row in data["extensions"])
    if target == "alpine" and source_has_vector:
        raise ValueError("Un dump contenant vector doit être restauré sur une image pgvector")
    if target == "vector":
        if not source_has_vector and not (folder / "alpine-verified.json").is_file():
            raise ValueError("Restaurer et vérifier la copie Alpine avant de tester pgvector")
        if not re.fullmatch(r"pgvector/pgvector@sha256:[a-f0-9]{64}", vector_image or ""):
            raise ValueError("Fournir le digest d'une image officielle pgvector qualifiée")
    image = vector_image if target == "vector" else data["image"]
    if target == "alpine":
        image = next((digest for digest in data["digests"] if digest.startswith("postgres@")), image)
    dump = folder / "postgres.dump"
    images = folder / "product-images.tar"
    for path in (dump, images):
        if checksum(path) != data["files"][path.name]:
            raise ValueError("Empreinte de sauvegarde différente du manifeste")
    with images.open("rb") as archive:
        expected_media = media_hashes(archive)

    project = f"stockpilot-qual-{folder.name}-{target}"
    password = secrets.token_urlsafe(32)
    env = {**os.environ, "PHASE21_IMAGE": image, "PHASE21_PORT": str(port), "PHASE21_PASSWORD": password}
    volumes = set(output("docker", "volume", "ls", "-q").decode().splitlines())
    if volumes.intersection({f"{project}_postgres", f"{project}_media"}):
        raise ValueError("Projet de qualification déjà utilisé : partir d'une nouvelle sauvegarde")
    compose = compose_command(project)
    run(*compose, "config", "--quiet", env=env)
    run(*compose, "up", "-d", "--wait", "postgres", env=env)
    postgres = output(*compose, "ps", "-q", "postgres", env=env).decode().strip()
    container = docker_object("container", postgres)
    if (container["Config"]["Labels"]["com.docker.compose.project"] != project
            or mounted_volume(container, "/var/lib/postgresql/data") != f"{project}_postgres"):
        raise ValueError("Montage PostgreSQL inattendu")
    write_json(folder / f"{target}-connection.json", {
        "project": project, "image": image, "port": port, "password": password, "container": postgres,
    })
    if query(postgres, "SELECT current_setting('server_version_num')::int / 10000;") != ["17"]:
        raise ValueError("Le serveur de restauration doit utiliser PostgreSQL 17")
    locale = read_denormalized(query(postgres, LOCALE))[0]
    if locale[:5] != data["locale"][:5]:
        raise ValueError("Encodage, fournisseur ou noms des locales différents : voir le runbook")
    with dump.open("rb") as archive:
        run(*execute(postgres, "pg_restore", "--exit-on-error", "--single-transaction",
                     "--no-owner", "--no-privileges"), stdin=archive, stderr=subprocess.PIPE)

    tables = read_denormalized(query(postgres, "BEGIN READ ONLY;\n" + INVENTORY + "ROLLBACK;"))
    fk = read_denormalized(query(postgres, FK))
    if tables != data["tables"] or fk != data["foreign_keys"] or not all(row[2] for row in fk):
        raise ValueError("Différence de contenu ou de clés étrangères")
    extensions = read_denormalized(query(postgres, EXTENSIONS))
    migration = query(postgres, "SELECT version_num FROM alembic_version;")
    if extensions != data["extensions"] or migration != data["migration"]:
        raise ValueError("Différence d'extensions ou de révision Alembic")

    mount = f"source={project}_media,target={MEDIA}"
    media_job = ("docker", "run", "--rm", "--network", "none", "--mount", f"type=volume,{mount}",
                 data["backend_image"], "tar", "-C", MEDIA)
    with images.open("rb") as archive:
        # -i garde le flux d'archive ouvert. Le volume historique est absent.
        run(*media_job[:2], "-i", *media_job[2:], "-xf", "-", stdin=archive)
    with subprocess.Popen((*media_job, "-cf", "-", "."), cwd=ROOT, stdout=subprocess.PIPE) as process:
        actual_media = media_hashes(process.stdout)
        process.stdout.read()
        if process.wait() or actual_media != expected_media:
            raise ValueError("Fichiers restaurés différents de la sauvegarde")

    docker_env = {
        **os.environ,
        "APP_ENV": "test",
        "JWT_SECRET": secrets.token_urlsafe(64),
        "DATABASE_URL": f"postgresql+psycopg://{ROLE}:{password}@postgres:5432/{DATABASE}",
    }
    reconciled = output(
        "docker", "run", "--rm", "--network", f"{project}_default", "--env", "APP_ENV",
        "--env", "JWT_SECRET", "--env", "DATABASE_URL", "--mount", f"type=volume,{mount},readonly",
        data["backend_image"], "python", "-m", "app.cli", "reconcile-stock", env=docker_env,
    ).decode()
    summary = {
        "postgres": query(postgres, "SHOW server_version;")[0],
        "locale": locale,
        "migration": migration,
        "extensions": extensions,
        "tables": len(tables),
        "foreign_keys": len(fk),
        "table_counts": {name: count for name, count, _ in tables},
        "media_count": len(actual_media),
        "reconciliation": reconciled.strip(),
    }
    write_json(folder / f"{target}-verified.json", summary)
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    backup_parser = commands.add_parser("backup")
    backup_parser.add_argument("--source", choices=tuple(SOURCE_PROJECTS), default="pgvector")
    backup_parser.add_argument("--backend-stopped", action="store_true")
    check = commands.add_parser("check-source")
    check.add_argument("folder", type=Path)
    check.add_argument("--backend-stopped", action="store_true")
    destination = commands.add_parser("restore")
    destination.add_argument("folder", type=Path)
    destination.add_argument("--target", required=True, choices=["alpine", "vector"])
    destination.add_argument("--port", type=int, required=True, choices=range(1024, 65536), metavar="PORT")
    destination.add_argument("--vector-image")
    args = parser.parse_args()
    if args.command == "backup":
        backup(args.source, stopped_backend=args.backend_stopped)
    else:
        folder = args.folder.resolve(strict=True)
        if folder.parent != BACKUPS.resolve() or not re.fullmatch(r"phase21-[a-z0-9-]+", folder.name):
            parser.error("Sélectionner un dossier de sauvegarde créé par la commande backup")
        if args.command == "check-source":
            check_source(folder, stopped_backend=args.backend_stopped)
        else:
            restore(folder, args.target, args.port, args.vector_image)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        # Ne pas réafficher de ligne de commande, de requête privée ou d'identifiant.
        sys.exit(f"Qualification interrompue ({type(error).__name__})"
                 + (f" : {error}" if type(error) is ValueError else ""))
