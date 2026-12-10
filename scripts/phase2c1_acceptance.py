"""Targeted acceptance checks on the fictitious Phase 2C.1 recipe only."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
import json
from math import ceil
import os
from pathlib import Path
import secrets
import sys
from time import monotonic, perf_counter, sleep
from uuid import UUID

from phase2c1_recipe import BUSINESS_DB, HEAD, IA_DB, NO_VECTOR_DB, ROOT, STABLE, TRANSITION_DB, UNKNOWN_DB, WORK, connect, url

import httpx
from sqlalchemy import create_engine, text, update
from sqlalchemy.orm import Session

sys.path.insert(0, str(ROOT / 'backend'))

from app.modules.auth.models import User
from app.modules.auth.security import hash_password

API = 'http://127.0.0.1:58091/api/v1'
ORIGIN = 'http://127.0.0.1:55191'
ROLES = ('ADMIN', 'STOCK_MANAGER', 'SALES_AGENT', 'CUSTOMER')


def artifact(name, result):
    (WORK / f'{name}.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def database_revision(name):
    with connect(name) as conn:
        return conn.execute('SELECT version_num FROM public.alembic_version').fetchone()[0]


def add_accounts(database):
    accounts = {role: {'username': f'p2c1.{role.lower()}.{secrets.token_hex(4)}',
                       'password': secrets.token_urlsafe(25)} for role in ROLES}
    with Session(create_engine(url(database, 'admin'), hide_parameters=True)) as session:
        assert session.scalar(text('SELECT current_database()')) == database
        for role, credentials in accounts.items():
            session.add(User(username=credentials['username'], display_name=f'Phase 2C.1 fictif {role}', role=role,
                             password_hash=hash_password(credentials['password']), is_active=True))
        session.commit()
    return accounts


def seed():
    sys.path.insert(0, str(ROOT / 'ai_lab/scripts'))
    import matching_fixtures
    from benchmark_retrieval import CORPUS, read_corpus
    from app.modules.catalog.models import Product

    with connect(IA_DB):
        matching_fixtures.ISOLATED_DATABASES.add(IA_DB)
    catalogue, _, _ = read_corpus(CORPUS)
    _, historical_matching, _ = matching_fixtures.load_manifest(matching_fixtures.CORPUS)
    with Session(create_engine(url(IA_DB, 'admin'), hide_parameters=True)) as session:
        matching_fixtures.seed(session, historical_matching)
        matching_fixtures.seed(session, catalogue)
        for item in catalogue['products']:
            session.execute(update(Product).where(Product.id == UUID(item['id']), Product.description.is_distinct_from(item['description']))
                            .values(description=item['description']))
        session.commit()
    run = WORK / 'browser'
    captures = run / 'captures'
    captures.mkdir(parents=True, exist_ok=True)
    artifact('browser-private', {'database': IA_DB, 'base_url': ORIGIN, 'api_url': 'http://127.0.0.1:58091', 'documents': True,
                               'catalog_matching': True, 'catalog_retrieval': True, 'run_dir': str(run),
                               'capture_dir': str(captures), 'accounts': add_accounts(IA_DB)})


def schema_probe():
    from fastapi.testclient import TestClient
    from app.core.config import get_settings
    from app.db.schema import IncompatibleSchema, inspect_schema
    from app.db.session import get_engine
    from app.main import create_app

    result = {}
    for name, expected in ((BUSINESS_DB, STABLE), (TRANSITION_DB, 'd2b000000002'), (IA_DB, HEAD),
                           (NO_VECTOR_DB, STABLE), (UNKNOWN_DB, 'c3dd31a7f104')):
        before = database_revision(name)
        assert before == expected
        accounts = add_accounts(name) if name != UNKNOWN_DB else None
        os.environ.update(DATABASE_URL=url(name, 'api').render_as_string(hide_password=False), APP_ENV='test',
                          JWT_SECRET=secrets.token_urlsafe(64), DOCUMENTS_MODE='disabled', CATALOG_ENCODER_URL='')
        get_settings.cache_clear()
        get_engine.cache_clear()
        try:
            with get_engine().connect() as connection:
                inspect_schema(connection)
        except IncompatibleSchema:
            assert name == UNKNOWN_DB
            result[name] = {'before': before, 'after': database_revision(name), 'accepted': False}
            continue
        assert accounts
        with TestClient(create_app()) as api:
            logged = api.post('/api/v1/auth/login', json=accounts['ADMIN'])
            logged.raise_for_status()
            headers = {'Authorization': 'Bearer ' + logged.json()['access_token']}
            paths = ('/ready', '/products', '/customers', '/stock/locations', '/documents')
            statuses = {path: api.get('/api/v1' + path, headers=headers).status_code for path in paths}
            assert statuses == {path: 404 if path == '/documents' else 200 for path in paths}, statuses
        result[name] = {'before': before, 'after': database_revision(name), 'accepted': True, 'http': statuses}
        assert result[name]['after'] == before
        if name == NO_VECTOR_DB:
            with connect(name) as connection:
                assert not connection.execute("SELECT 1 FROM pg_extension WHERE extname='vector'").fetchone()
            os.environ.update(DOCUMENTS_MODE='enabled', CATALOG_ENCODER_URL='http://catalog-encoder:9079')
            get_settings.cache_clear()
            with TestClient(create_app()) as api:
                logged = api.post('/api/v1/auth/login', json=accounts['ADMIN']).raise_for_status()
                headers = {'Authorization': 'Bearer ' + logged.json()['access_token']}
                result[name]['degraded'] = {
                    'ready': api.get('/api/v1/ready').status_code,
                    'documents': api.get('/api/v1/capabilities').json()['documents'],
                    'upload': api.post('/api/v1/documents', headers=headers,
                                       files={'file': ('fixture.pdf', b'%PDF-', 'application/pdf')}).status_code,
                    'retrieval': api.get('/api/v1/products/intelligent-search', headers=headers,
                                         params={'q': 'مقص'}).raise_for_status().json()['fallback'],
                }
                assert result[name]['degraded'] == {'ready': 200, 'documents': 'schema_unavailable',
                                                    'upload': 503, 'retrieval': 'empty_index'}
    artifact('schema', result)
    print(json.dumps(result))


@contextmanager
def client():
    with connect(IA_DB):
        accounts = add_accounts(IA_DB)
    with httpx.Client(base_url=API, timeout=12, trust_env=False, headers={'Origin': ORIGIN}) as api:
        token = api.post('/auth/login', json=accounts['ADMIN']).raise_for_status().json()['access_token']
        api.headers['Authorization'] = f'Bearer {token}'
        yield api


def upload(api, name):
    fixture = ROOT / 'ai_lab/datasets/synthetic/documents-v1' / name
    payload = fixture.read_bytes() + ('\n% phase2c1 ' + secrets.token_hex(8) + '\n').encode()
    response = api.post('/documents', files={'file': (name, payload, 'application/pdf')})
    response.raise_for_status()
    assert response.status_code == 202
    return '/documents/' + response.json()['id'], sha256(payload).hexdigest()


def wait_review(api, route):
    deadline = monotonic() + 60
    while monotonic() < deadline:
        row = api.get(route).raise_for_status().json()
        if row['status'] in ('REVIEW', 'FAILED'):
            assert row['status'] == 'REVIEW', row['attempts']
            return row
        sleep(.4)
    raise TimeoutError('Revue documentaire fictive indisponible.')


def ocr():
    result = {}
    with client() as api:
        assert api.get('/capabilities').json()['documents'] == 'ready'
        for language in ('fr', 'ar'):
            route, fingerprint = upload(api, f'fictif-test-{language}-scan.pdf')
            row = wait_review(api, route)
            assert row['extraction']['pages'][0]['engine'] == 'tesseract'
            assert sha256(api.get(route + '/original').raise_for_status().content).hexdigest() == fingerprint
            assert api.get(route + '/pages/1').raise_for_status().content.startswith(b'\x89PNG')
            result[language] = {'pages': row['page_count'], 'engine': 'tesseract', 'original_equal': True,
                                'lines': len(row['extraction']['lines'])}
    artifact('ocr', result)
    print(result)


def search_sample(api, phrase):
    started = perf_counter()
    response = api.get('/products/intelligent-search', params={'q': phrase})
    elapsed = (perf_counter() - started) * 1000
    raw = response.json() if response.is_success else {}
    return {'ms': round(elapsed, 3), 'http': response.status_code, 'fallback': raw.get('fallback'),
            'semantic': any('dense' in (row.get('retrieval') or {}) for row in raw.get('candidates', []))}


def load():
    result = {}
    phrases = ('مقص أزرق', 'cahier quadrillé A4', 'stylo noir', 'ruban adhésif', 'marqueur vert', 'قلم أزرق')
    with client() as api:
        for concurrent in (1, 2, 4, 8):
            route, _ = upload(api, 'fictif-test-ar-scan.pdf')
            with ThreadPoolExecutor(max_workers=concurrent) as pool:
                rows = list(pool.map(lambda i: search_sample(api, phrases[i % len(phrases)]), range(300)))
            assert wait_review(api, route)['status'] == 'REVIEW'
            result[str(concurrent)] = {'requests': rows, 'p95_ms': sorted(x['ms'] for x in rows)[ceil(0.95 * len(rows)) - 1],
                                       'semantic_count': sum(x['semantic'] for x in rows),
                                       'http_errors': sum(x['http'] != 200 for x in rows)}
    artifact('load', result)
    print(json.dumps({k: {f: v for f, v in row.items() if f != 'requests'} for k, row in result.items()}))


def business_load():
    result = {'baseline': [], 'combined': []}
    with client() as api:
        def stock(_):
            began = perf_counter()
            response = api.get('/stock/balances', params={'page_size': 20})
            return {'ms': round((perf_counter() - began) * 1000, 3), 'http': response.status_code}

        for mode in ('baseline', 'combined', 'combined', 'baseline'):
            if mode == 'baseline':
                result[mode].extend(stock(n) for n in range(60))
                continue
            routes = [upload(api, 'fictif-test-ar-scan.pdf')[0] for _ in range(3)]
            with ThreadPoolExecutor(max_workers=4) as pool:
                search = [pool.submit(search_sample, api, 'مقص مكتب 21 cm') for _ in range(80)]
                result[mode].extend(stock(n) for n in range(60))
                for future in search:
                    future.result()
            for route in routes:
                wait_review(api, route)
    summary = {mode: {'p95_ms': sorted(row['ms'] for row in rows)[ceil(.95 * len(rows)) - 1],
                      'http_errors': sum(row['http'] != 200 for row in rows)} for mode, rows in result.items()}
    artifact('load-business', {'summary': summary, 'requests': result})
    print(json.dumps(summary))


def cold():
    from phase2c1_backup import compose

    samples = []
    with client() as api:
        for number in range(1, 31):
            started = perf_counter()
            compose('restart', '-t', '1', 'catalog-encoder')
            pending = []
            while perf_counter() - started < 45:
                sample = search_sample(api, 'مقص مكتب 21 cm')
                pending.append(sample)
                if sample['semantic']:
                    break
                sleep(.35)
            else:
                raise TimeoutError('Premier résultat sémantique du sidecar indisponible.')
            outcome = {'cycle': number, 'ready_ms': round((perf_counter() - started) * 1000, 3), 'requests': pending}
            samples.append(outcome)
            artifact('cold', samples)
            print(number, outcome['ready_ms'], len(pending), flush=True)


def degraded():
    from phase2c1_backup import compose

    with client() as api:
        route, fingerprint = upload(api, 'fictif-test-fr-native.pdf')
        wait_review(api, route)
        try:
            compose('stop', 'catalog-encoder', 'document-worker')
            sample = search_sample(api, 'مقص مكتب 21 cm')
            assert sample['http'] == 200 and sample['fallback'] in {'encoder_unavailable', 'timeout'} and not sample['semantic'], sample
            for _ in range(46):
                if api.get('/capabilities').raise_for_status().json()['documents'] == 'worker_unavailable':
                    break
                sleep(.5)
            else:
                raise TimeoutError('Le bail de présence du worker n’a pas expiré.')
            reject = api.post('/documents', files={'file': ('fixture.pdf', b'%PDF-', 'application/pdf')})
            result = {'fallback': sample['fallback'], 'admission': reject.status_code,
                      'ready': api.get('/ready').status_code, 'readable_review': api.get(route).status_code,
                      'original_equal': sha256(api.get(route + '/original').raise_for_status().content).hexdigest() == fingerprint}
            assert result == {'fallback': sample['fallback'], 'admission': 503, 'ready': 200,
                              'readable_review': 200, 'original_equal': True}, result
        finally:
            compose('up', '-d', '--no-build', '--pull', 'never', '--wait', 'catalog-encoder', 'document-worker')
        result['semantic_recovered'] = search_sample(api, 'مقص مكتب 21 cm')['semantic']
        assert result['semantic_recovered'], result
    artifact('degraded', result)
    print(json.dumps(result))


def reconciliation():
    from phase2c1_backup import DOCUMENTS, database_index, file_index, reconcile, volume_tar

    fixture = ROOT / 'ai_lab/datasets/synthetic/documents-v1/fictif-test-fr-native.pdf'
    source = fixture.read_bytes() + ('\n% qualification ' + secrets.token_hex(8) + '\n').encode()
    with client() as api:
        def send(_):
            return api.post('/documents', files={'file': (fixture.name, source, 'application/pdf')})

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(send, range(2)))
        statuses = sorted(response.status_code for response in responses)
        assert statuses == [200, 202], statuses
        identifier = responses[0].json()['id']
        assert all(response.json()['id'] == identifier for response in responses)
        wait_review(api, '/documents/' + identifier)

    archive = file_index(volume_tar(DOCUMENTS))
    state = database_index(IA_DB)
    assert reconcile(state, archive) == {'missing': 0, 'invalid_originals': 0, 'orphans': 0}
    missing_key = f'{identifier}/original'
    orphan_key = '00000000-0000-4000-8000-000000000001/original'
    simulated = {key: value for key, value in archive.items() if key != missing_key}
    simulated[orphan_key] = sha256(b'fixture sans ligne SQL').hexdigest()
    recent = reconcile(state, simulated, recent={orphan_key})
    old = reconcile(state, simulated)
    assert recent == {'missing': 1, 'invalid_originals': 0, 'orphans': 0}
    assert old == {'missing': 1, 'invalid_originals': 0, 'orphans': 1}
    assert archive == file_index(volume_tar(DOCUMENTS))
    assert state == database_index(IA_DB)
    artifact('reconciliation', {'duplicates_http': statuses, 'published_documents': 1,
                                'synthetic_recent': recent, 'synthetic_old': old, 'copies_unchanged': True})
    print('Deux imports concurrents, une pièce publiée. Inventaire et délai de grâce vérifiés.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    checks = {'seed': seed, 'schema': schema_probe, 'ocr': ocr, 'load': load,
              'business-load': business_load, 'cold': cold, 'degraded': degraded, 'reconciliation': reconciliation}
    parser.add_argument('check', choices=checks)
    checks[parser.parse_args().check]()
