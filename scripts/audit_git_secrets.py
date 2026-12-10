"""Audit de contenu indexé/non ignoré ; sorties limitées aux métadonnées, jamais aux secrets."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import quote, unquote, urlsplit
from zipfile import ZipFile
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1]

def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT)


def private_values():
    values = set()
    key = ROOT / '.secrets/jwt.key'
    if key.is_file():
        values.add(key.read_text(encoding='ascii').strip())
    env_file = ROOT / '.env'
    if env_file.is_file():
        for name, value in dotenv_values(env_file, interpolate=False).items():
            if not value:
                continue
            if re.search(r'PASSWORD|SECRET|TOKEN|API_KEY|ENCRYPTION_KEY', name, re.I):
                values.add(value)
            elif re.search(r'(?:URL|DSN)$', name, re.I):
                try:
                    password = urlsplit(value).password
                except ValueError:
                    continue
                if password:
                    values.add(unquote(password))
    return values | {quote(value, safe='') for value in values}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worktree-only', action='store_true', help='Contrôler les fichiers actuels uniquement.')
    args = parser.parse_args()
    tracked=[p for p in git('ls-files','-z').decode().split('\0') if p]
    others=[p for p in git('ls-files','--others','--exclude-standard','-z').decode().split('\0') if p]
    private=private_values()
    patterns={
        'private_key':r'-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----',
        'provider_token':r'\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,}|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|AIza[A-Za-z0-9_-]{30,}|xox[baprs]-[A-Za-z0-9-]{20,})\b',
        'aws_access_key':r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',
        'jwt':r'\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b',
    }
    findings=[]
    worktree = [name for name in sorted(set(tracked + others)) if (ROOT / name).is_file()]
    sources = [('worktree', worktree)]
    if not args.worktree_only:
        sources.insert(0, ('index', tracked))
    for origin,paths in sources:
        for name in paths:
            raw=git('show',':'+name) if origin=='index' else (ROOT/name).read_bytes()
            content=raw.decode('utf-8',errors='replace')
            if name.endswith('.xlsx'):
                with ZipFile(BytesIO(raw)) as archive:content+='\n'.join(archive.read(n).decode('utf-8',errors='replace') for n in archive.namelist() if n.endswith('.xml'))
            for category,pattern in patterns.items():
                if re.search(pattern,content):findings.append({'origin':origin,'file':name,'category':category})
            if any(value and value in content for value in private):findings.append({'origin':origin,'file':name,'category':'local_private_value'})
            if name!='.env.example' and re.search(r'(?:^|/)(?:\.env(?:\..*)?|credentials|id_rsa|id_ed25519)$|\.(?:pem|key|pfx|p12|dump|backup)$',name,re.I):findings.append({'origin':origin,'file':name,'category':'sensitive_file'})
    ignored=lambda p:subprocess.run(['git','check-ignore','-q',p],cwd=ROOT).returncode==0
    result={'indexed_files':len(tracked),'worktree_files':len(worktree),'findings':findings,'env_ignored':ignored('.env'),'env_not_tracked':'.env' not in tracked,'jwt_key_ignored':ignored('.secrets/jwt.key'),'staged_changes':bool(git('diff','--cached','--name-only').strip())}
    (ROOT/'.cache').mkdir(exist_ok=True)
    report_name = 'git-secrets-audit-worktree.json' if args.worktree_only else 'git-secrets-audit.json'
    (ROOT / '.cache' / report_name).write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result,indent=2))
    if findings or not result['env_ignored'] or not result['env_not_tracked'] or not result['jwt_key_ignored']:raise SystemExit(1)


if __name__=='__main__':main()
