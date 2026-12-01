"""Audit de contenu indexé/non ignoré ; sorties limitées aux métadonnées, jamais aux secrets."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1]

def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT)


def main():
    tracked=[p for p in git('ls-files','-z').decode().split('\0') if p]
    others=[p for p in git('ls-files','--others','--exclude-standard','-z').decode().split('\0') if p]
    private=[]
    key=ROOT/'.secrets/jwt.key'
    if key.exists():private.append(key.read_text().strip())
    if (ROOT/'.env').exists():
        for name,value in dotenv_values(ROOT/'.env').items():
            if value and any(x in name.upper() for x in ('PASSWORD','SECRET','TOKEN','API_KEY')) and value not in {'stockpilot_dev_only','stockpilot_minio_dev_only'}:private.append(value)
    patterns={
        'private_key':r'-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----',
        'provider_token':r'\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,}|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|AIza[A-Za-z0-9_-]{30,}|xox[baprs]-[A-Za-z0-9-]{20,})\b',
        'aws_access_key':r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',
        'jwt':r'\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b',
    }
    findings=[]
    for origin,paths in [('index',tracked),('worktree',sorted(set(tracked+others)))]:
        for name in paths:
            if origin=='worktree' and not (ROOT/name).is_file():continue
            raw=git('show',':'+name) if origin=='index' else (ROOT/name).read_bytes()
            content=raw.decode('utf-8',errors='replace')
            if name.endswith('.xlsx'):
                with ZipFile(BytesIO(raw)) as archive:content+='\n'.join(archive.read(n).decode('utf-8',errors='replace') for n in archive.namelist() if n.endswith('.xml'))
            for category,pattern in patterns.items():
                if re.search(pattern,content):findings.append({'origin':origin,'file':name,'category':category})
            if any(value and value in content for value in private):findings.append({'origin':origin,'file':name,'category':'local_private_value'})
            if name!='.env.example' and re.search(r'(?:^|/)(?:\.env(?:\..*)?|credentials|id_rsa|id_ed25519)$|\.(?:pem|key|pfx|p12|dump|backup)$',name,re.I):findings.append({'origin':origin,'file':name,'category':'sensitive_file'})
    ignored=lambda p:subprocess.run(['git','check-ignore','-q',p],cwd=ROOT).returncode==0
    result={'indexed_files':len(tracked),'worktree_files':len(set(tracked+others)),'findings':findings,'env_ignored':ignored('.env'),'env_not_tracked':'.env' not in tracked,'jwt_key_ignored':ignored('.secrets/jwt.key'),'staged_changes':bool(git('diff','--cached','--name-only').strip())}
    (ROOT/'.cache').mkdir(exist_ok=True)
    (ROOT/'.cache/git-secrets-audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))
    if findings or not result['env_ignored'] or not result['env_not_tracked'] or not result['jwt_key_ignored']:raise SystemExit(1)


if __name__=='__main__':main()
