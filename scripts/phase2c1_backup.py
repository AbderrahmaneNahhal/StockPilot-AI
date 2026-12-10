"""Rehearse coordinated encrypted backup and recovery of fictitious recipe data."""

import argparse
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import io
import json
import os
from pathlib import PurePosixPath
import secrets
import subprocess
import sys
import tarfile
from time import monotonic, sleep

from psycopg import sql
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from phase2c1_recipe import IA_DB, OWNER, ROOT, WORK, connect, grants, url, verify
from phase2c1_acceptance import add_accounts, client, upload, wait_review

PROJECT = 'stockpilot-phase2c1'
COMPOSE = ['docker', 'compose', '-p', PROJECT, '--env-file', str(WORK / 'recipe.env'), '-f',
           str(ROOT / 'ai_lab/configs/phase_2c1/compose.yml')]
POSTGRES = PROJECT + '-postgres-1'
DOCUMENTS = PROJECT + '_documents'
WORKER_IMAGE = PROJECT + '-document-worker:latest'
CRYPT = """
const crypto = require('node:crypto');
const input = require('node:fs').readFileSync(0);
const key = Buffer.from(process.env.P2C1_ARCHIVE_KEY, 'hex');
if (process.argv[1] === 'encrypt') {
  const iv = crypto.randomBytes(12);
  const cipher = crypto.createCipheriv('aes-256-gcm', key, iv);
  const body = Buffer.concat([cipher.update(input), cipher.final()]);
  process.stdout.write(Buffer.concat([iv, cipher.getAuthTag(), body]));
} else {
  const decipher = crypto.createDecipheriv('aes-256-gcm', key, input.subarray(0, 12));
  decipher.setAuthTag(input.subarray(12, 28));
  process.stdout.write(Buffer.concat([decipher.update(input.subarray(28)), decipher.final()]));
}
"""
CHECK_RESTORED_API = """
import hashlib, json, os
from urllib.request import Request, urlopen
base = 'http://127.0.0.1:8000/api/v1'
credentials = {key: os.environ['P2C1_RESTORED_' + key.upper()] for key in ('username', 'password')}
request = Request(base + '/auth/login', data=json.dumps(credentials).encode(), headers={'Content-Type': 'application/json'})
with urlopen(request, timeout=4) as response:
    token = json.load(response)['access_token']
headers = {'Authorization': 'Bearer ' + token}
route = '/documents/' + os.environ['P2C1_RESTORED_DOCUMENT']
with urlopen(Request(base + route, headers=headers), timeout=4) as response:
    assert json.load(response)['status'] in ('REVIEW', 'VALIDATED')
with urlopen(Request(base + route + '/original', headers=headers), timeout=4) as response:
    assert hashlib.sha256(response.read()).hexdigest() == os.environ['P2C1_RESTORED_DIGEST']
with urlopen(Request(base + route + '/pages/1', headers=headers), timeout=4) as response:
    assert response.read(8) == b'\\x89PNG\\r\\n\\x1a\\n'
with urlopen(base + '/ready', timeout=4) as response:
    assert response.status == 200
"""


def run(*args, data=None, timeout=60):
    result = subprocess.run(args, cwd=ROOT, input=data, capture_output=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f'Échec de la commande de recette {args[0]} {args[1]} ({result.returncode}).')
    return result.stdout


def compose(*args):
    return run(*COMPOSE, *args)


def crypto(data, key, operation):
    return subprocess.run(['node', '-e', CRYPT, operation], input=data, capture_output=True, check=True,
                          env={**os.environ, 'P2C1_ARCHIVE_KEY': key}, timeout=30).stdout


def file_index(archive, *, modified=None):
    inventory = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as files:
        for member in files:
            path = PurePosixPath(member.name)
            if path.is_absolute() or '..' in path.parts or not (member.isfile() or member.isdir()):
                raise ValueError('Entrée non régulière dans la sauvegarde documentaire.')
            if member.isfile():
                name = str(path)
                if name in inventory:
                    raise ValueError('Chemin dupliqué dans la sauvegarde documentaire.')
                with files.extractfile(member) as handle:
                    inventory[name] = file_digest(handle, 'sha256').hexdigest()
                if modified is not None:
                    modified[name] = member.mtime
    return inventory


def database_index(database):
    with connect(database) as conn:
        docs = conn.execute('SELECT id, sha256, page_count, status, to_jsonb(d)::text FROM documents d ORDER BY id').fetchall()
        jobs = conn.execute('SELECT id, document_id, number, status, to_jsonb(a)::text FROM document_attempts a ORDER BY id').fetchall()
        schema = conn.execute('SELECT version_num FROM public.alembic_version').fetchone()[0]
    return schema, docs, jobs


def reconcile(index, inventory, *, recent=frozenset()):
    _, docs, attempts = index
    expected = {f'{doc[0]}/original': doc[1] for doc in docs}
    pages = {doc[0]: doc[2] for doc in docs}
    published = {f'{job[1]}/{job[0]}/page-{n}.png' for job in attempts if job[3] == 'SUCCEEDED'
                 for n in range(1, pages[job[1]] + 1)}
    attempts_by_directory = {f'{job[1]}/{job[0]}' for job in attempts}
    unreferenced = {name for name in inventory if name.endswith('/original') and name not in expected
                    or '/page-' in name and str(PurePosixPath(name).parent) not in attempts_by_directory}
    return {'missing': len((expected.keys() | published) - inventory.keys()),
            'invalid_originals': sum(inventory[name] != digest for name, digest in expected.items() if name in inventory),
            'orphans': len(unreferenced - recent)}


def volume_tar(volume):
    if volume != DOCUMENTS and not volume.startswith(PROJECT + '_restore_'):
        raise ValueError('Volume hors qualification.')
    return run('docker', 'run', '--rm', '--network', 'none', '--read-only', '--user', '0',
               '--mount', f'type=volume,source={volume},target=/saved,readonly',
               WORKER_IMAGE, 'tar', '-C', '/saved', '-cf', '-', '.')


def restore(cutoff, source_index, database_archive, document_archive, key):
    began = monotonic()
    failure_time = datetime.now(timezone.utc)
    nonce = secrets.token_hex(5)
    target = f'stockpilot_phase2c1_restore_{nonce}_test'
    volume = PROJECT + '_restore_' + nonce
    with connect(IA_DB, autocommit=True) as conn:
        identifier = sql.Identifier(target)
        conn.execute(sql.SQL('CREATE DATABASE {} OWNER {}').format(identifier, sql.Identifier(OWNER)))
        conn.execute(sql.SQL('REVOKE ALL ON DATABASE {} FROM PUBLIC').format(identifier))
    with connect(target):
        run('docker', 'exec', '-i', POSTGRES, 'pg_restore', '--exit-on-error', '-U', 'phase2c1_provisioner',
            '-d', target, data=crypto(database_archive, key, 'decrypt'))
    with connect(target) as conn:
        grants(conn, target)
    doc_bytes = crypto(document_archive, key, 'decrypt')
    before = file_index(doc_bytes)
    run('docker', 'volume', 'create', '--label', f'com.docker.compose.project={PROJECT}', volume)
    run('docker', 'run', '--rm', '-i', '--network', 'none', '--user', '0', '--mount',
        f'type=volume,source={volume},target=/saved', WORKER_IMAGE, 'tar', '-C', '/saved', '-xpf', '-', data=doc_bytes)
    after = file_index(volume_tar(volume))
    assert before == after and database_index(target) == source_index
    integrity = reconcile(source_index, after)
    assert not any(integrity.values()), integrity
    assert all(verify(target).values())
    return target, volume, {'rpo_seconds': (failure_time - cutoff).total_seconds(),
                            'rto_seconds': monotonic() - began, 'files': len(after), 'documents': len(source_index[1]),
                            'attempts': len(source_index[2]), 'acl_ok': True, **integrity}


def process_restored(target, volume, pending, report):
    began = monotonic()
    connection = url(target, 'worker').set(host='postgres', port=5432).render_as_string(hide_password=False)
    env_file = WORK / (target + '.env')
    env_file.write_text(f'APP_ENV=test\nDOCUMENTS_MODE=enabled\nDOCUMENT_ROOT=/app/storage/documents\nDATABASE_URL={connection}\n', encoding='ascii')
    name = f'{PROJECT}-restore-{target.split("_")[-2]}'
    run('docker', 'run', '-d', '--name', name, '--label', f'com.docker.compose.project={PROJECT}',
        '--network', PROJECT + '_data', '--env-file', str(env_file), '--mount',
        f'type=volume,source={volume},target=/app/storage/documents', WORKER_IMAGE)
    try:
        while monotonic() - began < 65:
            with connect(target) as conn:
                attempts = [row[0] for row in conn.execute('SELECT status FROM document_attempts WHERE document_id=%s ORDER BY number', (pending,))]
                state = conn.execute('SELECT status FROM documents WHERE id=%s', (pending,)).fetchone()[0]
                if state == 'REVIEW':
                    assert attempts == ['INTERRUPTED', 'SUCCEEDED'], attempts
                    report['recovered_attempts'] = attempts
                    report['rto_seconds'] += monotonic() - began
                    assert not any(reconcile(database_index(target), file_index(volume_tar(volume))).values())
                    return
            sleep(.5)
        raise TimeoutError('Le bail restauré n’a pas été repris.')
    finally:
        run('docker', 'stop', name)


def verify_restored_api(target, volume):
    began = monotonic()
    _, docs, _ = database_index(target)
    doc = next(row for row in docs if row[3] in ('REVIEW', 'VALIDATED'))
    account = add_accounts(target)['ADMIN']
    connection = url(target, 'api').set(host='postgres', port=5432).render_as_string(hide_password=False)
    nonce = secrets.token_hex(4)
    env_file = WORK / (target + '-api-' + nonce + '.env')
    env_file.write_text('\n'.join([
        'APP_ENV=test', 'DOCUMENTS_MODE=paused', 'DOCUMENT_ROOT=/app/storage/documents',
        f'DATABASE_URL={connection}', f'JWT_SECRET={secrets.token_urlsafe(64)}',
        f'P2C1_RESTORED_DOCUMENT={doc[0]}', f'P2C1_RESTORED_DIGEST={doc[1]}',
        f'P2C1_RESTORED_USERNAME={account["username"]}', f'P2C1_RESTORED_PASSWORD={account["password"]}', '',
    ]), encoding='ascii')
    name = f'{PROJECT}-restored-api-{nonce}'
    run('docker', 'run', '-d', '--name', name, '--label', f'com.docker.compose.project={PROJECT}',
        '--network', PROJECT + '_data', '--env-file', str(env_file), '--mount',
        f'type=volume,source={volume},target=/app/storage/documents,readonly', PROJECT + '-backend:latest')
    try:
        while monotonic() - began < 25:
            probe = subprocess.run(['docker', 'exec', name, 'python', '-c',
                                    "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/api/v1/ready', timeout=2)"],
                                   capture_output=True, timeout=6)
            if probe.returncode == 0:
                break
            sleep(.4)
        else:
            raise TimeoutError('L’API restaurée ne passe pas en readiness.')
        run('docker', 'exec', name, 'python', '-c', CHECK_RESTORED_API)
        return monotonic() - began
    finally:
        run('docker', 'stop', name)


def inventory_only():
    # Report age and consistency aggregates without exposing paths or editing copies.
    cutoff = datetime.now(timezone.utc).timestamp()
    modified = {}
    files = file_index(volume_tar(DOCUMENTS), modified=modified)
    recent = {name for name, timestamp in modified.items() if cutoff - timestamp < 3600}
    oldest = cutoff - 30 * 86400
    result = reconcile(database_index(IA_DB), files, recent=recent)
    result.update(files=len(files), recent_files=len(recent), fictitious_age_preview=sum(t <= oldest for t in modified.values()),
                  orphan_grace_seconds=3600, read_only=True)
    (WORK / 'inventory.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result))


def main():
    sys.path.insert(0, str(ROOT / 'backend'))
    from app.core.config import get_settings
    from app.modules.documents.queue import claim

    # Check the deployment identity before every exercise, without reading container environment variables.
    inspected = json.loads(run('docker', 'inspect', POSTGRES, PROJECT + '-backend-1', PROJECT + '-document-worker-1'))
    assert all(row['Config']['Labels']['com.docker.compose.project'] == PROJECT for row in inspected)
    volumes = json.loads(run('docker', 'volume', 'inspect', DOCUMENTS))
    assert volumes[0]['Labels']['com.docker.compose.project'] == PROJECT
    with connect(IA_DB):
        pass
    key = secrets.token_hex(32)
    evidence = []
    for scenario in ('quiescent', 'reclaim'):
        archive_dir = WORK / ('backup-' + scenario + '-' + secrets.token_hex(4))
        archive_dir.mkdir()
        (archive_dir / 'key.private').write_text(key, encoding='ascii')
        pending = None
        try:
            with client() as api:
                route, _ = upload(api, 'fictif-test-fr-native.pdf')
                wait_review(api, route)
                compose('stop', 'document-worker')
                if scenario == 'reclaim':
                    route, _ = upload(api, 'fictif-test-fr-native.pdf')
                    with Session(create_engine(url(IA_DB, 'worker'), hide_parameters=True)) as session:
                        get_settings().document_timeout_seconds = 1
                        held = claim(session)
                        assert held and route.endswith(str(held.document_id))
                        pending = held.document_id
            compose('stop', 'backend')
            cutoff = datetime.now(timezone.utc)
            index = database_index(IA_DB)
            database_archive = crypto(run('docker', 'exec', POSTGRES, 'pg_dump', '-Fc', '-U', 'phase2c1_provisioner', '-d', IA_DB), key, 'encrypt')
            doc_archive = crypto(volume_tar(DOCUMENTS), key, 'encrypt')
            manifest = {}
            for name, data in [('database.enc', database_archive), ('documents.enc', doc_archive)]:
                (archive_dir / name).write_bytes(data)
                manifest[name] = sha256(data).hexdigest()
            (archive_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        finally:
            compose('up', '-d', '--no-build', '--pull', 'never', '--wait', 'backend', 'document-worker')
        verified = {name: (archive_dir / name).read_bytes() for name in manifest}
        assert {name: sha256(data).hexdigest() for name, data in verified.items()} == manifest
        target, volume, report = restore(cutoff, index, verified['database.enc'], verified['documents.enc'], key)
        if pending:
            process_restored(target, volume, pending, report)
        report['http_recovery_seconds'] = verify_restored_api(target, volume)
        report['rto_seconds'] += report['http_recovery_seconds']
        evidence.append({'scenario': scenario, 'database': target, **report})
        (WORK / 'restore.json').write_text(json.dumps(evidence, indent=2), encoding='utf-8')
        print(json.dumps(evidence[-1]), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inventory', action='store_true', help='Inventaire en lecture seule, sans restauration.')
    parser.add_argument('--restored-http', action='store_true', help='Qualifier les lectures HTTP sur les deux restaurations existantes.')
    args = parser.parse_args()
    if args.inventory:
        inventory_only()
    elif args.restored_http:
        results = json.loads((WORK / 'restore.json').read_bytes())
        for row in results:
            database = row['database']
            volume = PROJECT + '_restore_' + database.split('_')[-2]
            inventory = json.loads(run('docker', 'volume', 'inspect', volume))
            assert inventory[0]['Labels']['com.docker.compose.project'] == PROJECT
            row['http_recovery_seconds'] = verify_restored_api(database, volume)
        (WORK / 'restore-http.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
        print(json.dumps(results))
    else:
        main()
