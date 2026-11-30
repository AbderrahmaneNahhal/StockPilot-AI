"""Génère une clé locale aléatoire sans l'afficher ni modifier .env."""

from pathlib import Path
import secrets

root = Path(__file__).resolve().parents[1]
target = root / ".secrets" / "jwt.key"
target.parent.mkdir(mode=0o700, exist_ok=True)
try:
    with target.open("x", encoding="ascii") as stream:
        stream.write(secrets.token_urlsafe(64))
    target.chmod(0o600)
    print("Clé JWT locale créée dans .secrets/jwt.key (ignorée par Git).")
except FileExistsError:
    print("Clé JWT existante conservée. Aucun secret affiché.")
