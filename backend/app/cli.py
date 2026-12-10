"""Commandes locales : aucun mot de passe n'est accepté dans les arguments."""

import argparse
from getpass import GetPassWarning, getpass
import os
from pathlib import Path
import re
import time
import warnings

from pydantic import TypeAdapter, ValidationError

from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.domain import audit, normalize_name
from app.db.session import get_engine
from app.modules.auth.models import User
from app.modules.auth.repository import revoke_user_sessions
from app.modules.auth.schemas import UserCreate, UserUpdate, Username
from app.modules.auth.security import hash_password, verify_password
from app.modules.auth.service import create_user
from app.modules.catalog.models import Brand, Category, Product
from app.modules.catalog.schemas import ProductCreate
from app.modules.catalog.service import save_product


def prompt_new_password() -> str:
    # getpass peut sinon basculer sur une saisie visible : refuser ce repli.
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = getpass("Nouveau mot de passe (12 à 128 caractères) : ")
            confirmation = getpass("Confirmer le mot de passe : ")
    except GetPassWarning:
        raise ValueError(
            "Saisie masquée indisponible. Utilisez un terminal interactif "
            "avec docker compose exec, sans -T ni redirection."
        ) from None
    if password != confirmation:
        raise ValueError("Les mots de passe ne correspondent pas.")
    return password


def bootstrap_admin(username: str | None, display_name: str | None) -> None:
    username = username or input("Identifiant du premier administrateur : ").strip()
    display_name = display_name or input("Nom affiché : ").strip()
    password = os.environ.get("STOCKPILOT_ADMIN_PASSWORD")
    if not password:
        password = prompt_new_password()
    data = UserCreate(username=username, display_name=display_name, password=password, role="ADMIN")
    with Session(get_engine()) as session:
        session.execute(text("SELECT pg_advisory_xact_lock(71001)"))
        if session.scalar(
            select(func.count()).select_from(User).where(User.role == "ADMIN", User.is_active)
        ):
            raise ValueError(
                "Un administrateur actif existe déjà. Utilisez la gestion des utilisateurs."
            )
        create_user(session, data, None)
    print("Premier administrateur créé. Aucun identifiant secret affiché.")


def reset_password(username: str) -> None:
    try:
        username = TypeAdapter(Username).validate_python(username)
    except ValidationError:
        raise ValueError("Format d’identifiant invalide.") from None
    # Validation identique à une modification administrative, sans transformer
    # le mot de passe (espaces et casse font partie du secret).
    entered = prompt_new_password()
    try:
        data = UserUpdate(password=entered)
    except ValidationError:
        raise ValueError(
            "Le nouveau mot de passe doit contenir 12 à 128 caractères, dont au moins un caractère non blanc."
        ) from None
    password = data.password.get_secret_value()
    with Session(get_engine()) as session:
        user = session.scalar(select(User).where(User.username == username).with_for_update())
        if not user:
            raise ValueError("Utilisateur introuvable. Aucun compte créé ni modifié.")
        hashed = hash_password(password)
        if not verify_password(password, hashed):
            raise ValueError("Vérification du nouveau mot de passe impossible. Opération annulée.")
        user.password_hash = hashed
        revoke_user_sessions(session, user.id)
        audit(
            session,
            None,
            "user",
            user.id,
            "password_reset_cli",
            {"source": "local_cli", "sessions_revoked": True},
        )
        session.commit()
    print(
        "Mot de passe réinitialisé et sessions révoquées. "
        "Rôle et activation inchangés ; limites de connexion conservées."
    )


DEMO_NAMES = [
    "Stylo bleu",
    "Stylo noir",
    "Stylo rouge",
    "Crayon graphite",
    "Gomme blanche",
    "Taille-crayon",
    "Cahier 96 pages",
    "Cahier 192 pages",
    "Papier A4",
    "Papier couleur",
    "Classeur A4",
    "Pochette transparente",
    "Chemise cartonnée",
    "Intercalaire A4",
    "Agrafeuse",
    "Agrafes",
    "Règle 30 cm",
    "Équerre",
    "Compas",
    "Calculatrice scolaire",
    "Colle bâton",
    "Ruban adhésif",
    "Ciseaux scolaires",
    "Surligneur jaune",
    "Marqueur tableau",
    "Feutres couleur",
    "Ardoise",
    "Protège-cahier",
    "Bloc-notes",
    "Enveloppes",
]


def seed_demo() -> None:
    if get_settings().app_env not in {"development", "test"}:
        raise ValueError("Les données fictives sont réservées au développement et aux tests.")
    created = 0
    with Session(get_engine()) as session:
        session.execute(text("SELECT pg_advisory_xact_lock(71002)"))
        categories, brands = [], []
        for model, names, collection in [
            (
                Category,
                [
                    "Démo · Écriture",
                    "Démo · Cahiers et papier",
                    "Démo · Classement",
                    "Démo · Accessoires",
                ],
                categories,
            ),
            (Brand, ["Démo · Atlas Papier", "Démo · Plume École", "Démo · Bureau Horizon"], brands),
        ]:
            for name in names:
                item = session.scalar(select(model).where(model.name_key == normalize_name(name)))
                if item is None:
                    item = model(name=name, name_key=normalize_name(name))
                    session.add(item)
                    session.flush()
                collection.append(item)
        for index, name in enumerate(DEMO_NAMES, 1):
            sku = f"DEMO-{index:03d}"
            if session.scalar(select(Product.id).where(Product.sku == sku)):
                continue
            ref_carton = index % 7 == 0
            packages = [
                {
                    "name": "Carton" if ref_carton else "Boîte",
                    "unit": "CARTON" if ref_carton else "BOX",
                    "factor": "1",
                    "is_reference": True,
                    "manufacturer_barcodes": (
                        [{"value": f"0000{index:08d}", "format": "CODE128"}]
                        if index % 3 == 0
                        else []
                    ),
                }
            ]
            if not ref_carton and index % 4 != 0:
                packages.append(
                    {
                        "name": "Carton",
                        "unit": "CARTON",
                        "factor": str(10 + index % 4 * 5),
                        "is_reference": False,
                    }
                )
            save_product(
                session,
                ProductCreate(
                    sku=sku,
                    name=f"[FICTIF] {name}",
                    description="Donnée de démonstration fictive. Aucun prix ni stock réel.",
                    category_id=categories[(index - 1) % len(categories)].id,
                    brand_id=brands[(index - 1) % len(brands)].id,
                    pieces_per_box=50 if not ref_carton else None,
                    packagings=packages,
                    is_active=index % 10 != 0,
                    characteristics={"Origine": "Démonstration fictive"},
                ),
                None,
                is_demo=True,
                do_commit=False,
            )
            created += 1
        session.commit()
    print(f"Démonstration fictive : {created} produit(s) ajouté(s), sans duplication.")


def cleanup_images(apply: bool) -> None:
    root = get_settings().media_root.resolve()
    with Session(get_engine()) as session:
        referenced = set(
            session.scalars(select(Product.image_key).where(Product.image_key.is_not(None))).all()
        )
    candidates = [
        path
        for path in root.glob("*.jpg")
        if re.fullmatch(r"[a-f0-9]{32}\.jpg", path.name)
        and not path.is_symlink()
        and path.name not in referenced
        and time.time() - path.stat().st_mtime > 3600
    ]
    if apply:
        for path in candidates:
            path.unlink()
    print(
        f"Images orphelines de plus d’une heure : {len(candidates)}. "
        + (
            "Nettoyage effectué."
            if apply
            else "Simulation, aucun fichier supprimé. Ajouter --apply pour confirmer."
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Administration locale StockPilot AI")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "reconcile-stock", help="Comparer le registre, les soldes et les réservations sans écriture"
    )
    bootstrap = commands.add_parser("bootstrap-admin")
    bootstrap.add_argument("--username")
    bootstrap.add_argument("--display-name")
    reset = commands.add_parser("reset-password", help="Réinitialisation locale à saisie masquée")
    reset.add_argument("--username", required=True)
    demo = commands.add_parser("seed-demo")
    demo.add_argument("--confirm-fictitious", action="store_true", required=True)
    partners = commands.add_parser("seed-partners")
    partners.add_argument("--confirm-fictitious", action="store_true", required=True)
    imports = commands.add_parser("cleanup-imports")
    imports.add_argument("--apply", action="store_true")
    cleanup = commands.add_parser("cleanup-images")
    cleanup.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "reconcile-stock":
            from app.modules.stocks.service import reconcile

            with Session(
                get_engine().execution_options(isolation_level="REPEATABLE READ")
            ) as session:
                result = reconcile(session)
                print(
                    f"Rapprochement : {result['balances_checked']} solde(s), {len(result['mismatches'])} écart(s). Aucune écriture."
                )
                if not result["consistent"]:
                    raise ValueError(
                        "Incohérence détectée : investigation nécessaire, aucun solde modifié."
                    )
        elif args.command == "bootstrap-admin":
            bootstrap_admin(args.username, args.display_name)
        elif args.command == "reset-password":
            reset_password(args.username)
        elif args.command == "seed-demo":
            seed_demo()
        elif args.command == "seed-partners":
            from app.modules.partners.demo import seed_partners

            with Session(get_engine()) as session:
                seed_partners(session)
        elif args.command == "cleanup-imports":
            from app.modules.partners.demo import cleanup_batches

            with Session(get_engine()) as session:
                cleanup_batches(session, args.apply)
        else:
            cleanup_images(args.apply)
    except Exception as error:
        # Les ValidationError peuvent contenir la saisie : ne jamais les afficher.
        if isinstance(error, ValueError) and type(error) is ValueError:
            print(str(error))
        elif args.command == "reset-password" and isinstance(error, DBAPIError):
            state = getattr(error.orig, "sqlstate", None)
            if isinstance(state, str) and re.fullmatch(r"[0-9A-Z]{5}", state):
                print(f"Réinitialisation non confirmée par PostgreSQL (SQLSTATE {state}).")
            else:
                print("Réinitialisation non confirmée par PostgreSQL. Vérifier la connexion à la base.")
        else:
            print(
                "Opération refusée. Vérifier la configuration et les contraintes, sans afficher de secret."
            )
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
