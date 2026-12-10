# StockPilot AI

La phase 2B livre la recherche hybride E5 CPU dans la recette documentaire
isolée, avec candidatures expliquées et repli lexical. Les mesures couvrent
le français, l’arabe, la Darija latine et les entrées mixtes, ainsi qu’une
qualification visuelle sur rendus synthétiques. [Rapport 2B](docs/PHASE_2B_REPORT.md)

La phase 2C a entraîné et comparé des variantes E5 sur un corpus commercial
synthétique gelé. E5 pré-entraîné reste la référence de recette.
[Rapport 2C](docs/PHASE_2C_REPORT.md) · [Résultats](docs/phase_2c_results/comparaison.csv)

Plateforme intelligente multimodale et agentique de gestion commerciale et d’aide
à la décision, spécialisée dans les grossistes en fournitures scolaires et
bureautiques de Derb Omar, Casablanca.

Projet académique de cinquième année d’ingénierie Big Data et IA et de Master IA2.
L’objectif est une application exploitable sur le terrain ; la réutilisation dans
le projet d’innovation reste soumise aux règles académiques applicables.

## État actuel · Phase 2C.1

**Documents intelligents** permet d’importer des factures fournisseurs et
des bons de livraison en PDF, PNG ou JPEG. Le worker CPU lit le texte PDF ou
exécute Tesseract en français et en arabe. La revue permet de retrouver les
preuves sur la page, corriger les champs et valider une version du résultat.
Ces fonctions sont disponibles dans la recette isolée avec des pièces fictives.
Le profil métier démarre indépendamment. L’admission documentaire nécessite un
schéma compatible et un worker disponible. La recherche assistée utilise E5 dans
la recette qualifiée et conserve le rapprochement lexical en cas d’indisponibilité.
[Exécution et verdicts de la Phase 2C.1](docs/PHASE_2C1_REPORT.md) ·
[Rapport documentaire 2A.1](docs/PHASE_2A_1_REPORT.md)

La démonstration isolée écoute sur `http://127.0.0.1:55181/#documents` après
démarrage. Les exemples sont dans `ai_lab/datasets/synthetic/documents-v1/`.
[Manifeste du corpus](ai_lab/datasets/synthetic/documents-v1/manifest.json)

La pile principale utilise **PostgreSQL 17.12 avec pgvector 0.8.7 et
pg_trgm 1.6**. Le catalogue métier de la phase 1C conserve ses données et
utilise un tri déterministe. La pile PostgreSQL Alpine historique demeure
arrêtée et ses volumes sont conservés.
[Rapport de bascule](docs/PHASE_2_3_REPORT.md)

La recette automatisée de la phase 2.3 compte **141 tests backend**,
**55 tests frontend** et **27 scénarios Chromium**. La recette historique
reste documentée. [Rapport E2E 1B/1C](docs/PHASE_1B_1C_E2E_REPORT.md)
Relance depuis la racine :
`.\backend\.venv\Scripts\python.exe scripts/run_e2e.py`.
L’exécuteur crée une nouvelle base fictive isolée et conserve les données principales.

**Implémenté :** socle Phase 0 conservé, authentification JWT/Argon2id avec sessions
révocables, RBAC serveur, utilisateurs, profil, catégories, marques, catalogue
paginé, conditionnements et conversions, codes fabricants/internes Code 128,
étiquettes individuelles/groupées et images privées sur volume persistant.
Les opérations sensibles sont journalisées sans mots de passe ni tokens.

**Phase 1B :** fiches clients/fournisseurs, association facultative à un compte
CUSTOMER, relations produits-fournisseurs avec prix de référence et unités,
import CSV/Excel prévalidé et confirmé, exports filtrés, historique privé des lots.
Les références fournisseurs provisoires et toutes les données Phase 1A sont conservées.

La Phase 1C ajoute emplacements configurables, stock camion, registre immuable,
transferts atomiques, réservations, dommages/quarantaines, inventaires, seuils,
import initial compté, exports et tableau de bord logistique calculé.
Voir [la gestion des stocks](docs/STOCK_MANAGEMENT.md),
[le rapport Phase 1C](docs/PHASE_1C_REPORT.md) et
[la recette combinée 1B/1C](docs/PHASE_1B_1C_MANUAL_TESTS.md).

**Prévu, non implémenté :**
transactions commerciales, modèles génératifs, espace B2B et application mobile. Le dashboard
n’affiche aucune statistique commerciale fictive. Aucun modèle IA ni compte
payant n’est requis. Cette version sert au développement local.

Les résultats d’exécution et limites de validation figurent dans
[le rapport Phase 1B](docs/PHASE_1B_REPORT.md). Le
[rapport Phase 0](docs/PHASE_0_REPORT.md) conserve l’historique de l’initialisation.

## Architecture et stack

Monolithe modulaire Python 3.11, FastAPI, Pydantic Settings, SQLAlchemy 2,
Psycopg 3, Alembic et PostgreSQL 17 avec pgvector. Interface React 19, TypeScript 5.9,
Vite 7 et Tailwind CSS 4. Tests Pytest et Vitest/Testing Library. Les versions
résolues sont enregistrées dans `backend/requirements*.lock` et
`frontend/package-lock.json` ; les contraintes de mise à jour restent séparées.

```mermaid
flowchart LR
    Browser[Navigateur] --> Web[React / Vite ou Nginx]
    Web -->|/api/v1| API[FastAPI]
    API --> Services[Services métier futurs]
    API --> DB[(PostgreSQL 17 · pgvector · pg_trgm)]
    API --> Storage[(Documents privés)]
    Worker[Worker documentaire CPU] --> DB
    Worker --> Storage
```

```text
backend/app/{api/v1,core,db,modules,ai}  API et frontières des futurs modules
backend/alembic/                       Migrations versionnées
backend/tests/                         Tests unitaires et intégration explicite
frontend/src/                          Interface, services HTTP et tests
mobile/                               Périmètre Flutter futur
data/                                 Politique des données
docs/                                 Spécifications, architecture et suivi
scripts/                              Vérification de la stack démarrée
```

## Démarrage Windows avec Docker

Prérequis : Git, Docker Desktop avec moteur Linux opérationnel et Docker Compose.
Depuis la racine, copier `.env.example` vers `.env` si nécessaire, puis remplir
`POSTGRES_DB`, `POSTGRES_USER` et `POSTGRES_PASSWORD` dans ce fichier privé.
Pour une base déjà initialisée, renseigner les identifiants actuels.
[Configuration et encodage de l’URL native](docs/DEVELOPMENT.md)

```powershell
# Sur ce poste ; autre installation : py -3.11 scripts/init_secrets.py
$Python311 = "$env:LOCALAPPDATA\Python\pythoncore-3.11-64\python.exe"
& $Python311 scripts/init_secrets.py
docker compose config --quiet
docker compose build backend frontend
docker compose up -d --wait postgres
docker compose run --rm --no-deps backend alembic upgrade head
docker compose up -d --wait
docker compose ps
.\scripts\verify-stack.ps1
```

Si PowerShell bloque les scripts, exécuter les commandes HTTP de
[DEVELOPMENT.md](docs/DEVELOPMENT.md) individuellement, sans changer la politique
d’exécution du système. Ne pas écraser un `.env` personnalisé existant.

| Accès | URL par défaut |
| --- | --- |
| Interface web | http://localhost:5173 |
| Swagger | http://localhost:8000/docs |
| ReDoc | http://localhost:8000/redoc |
| OpenAPI JSON | http://localhost:8000/openapi.json |
| API vivante | http://localhost:8000/api/v1/health |
| API et PostgreSQL prêts | http://localhost:8000/api/v1/ready |

Les ports sont configurables dans `.env`. Les commandes de migration
s’exécutent lors de l’initialisation ou d’une montée de version.
Au démarrage, le backend contrôle la compatibilité de la révision en lecture
seule. Une pile compatible se relance avec `docker compose up -d`.
Nginx sert le frontend et relaie l’API.

Le projet officiel `stockpilot-ai-pgvector` utilise
`stockpilot-ai-pgvector_postgres_data` et
`stockpilot-ai-pgvector_product_images`. Pour arrêter les services,
utiliser `docker compose stop`. Les sauvegardes se font depuis la racine
avec `py -3.11 scripts/qualify_postgres.py backup --source pgvector`.
[Sauvegardes et retour arrière](docs/PHASE_2_1_POSTGRES_RUNBOOK.md)

Créer ensuite le **premier administrateur**, avec saisie masquée du mot de passe :

```powershell
docker compose exec backend python -m app.cli bootstrap-admin
```

Aucun administrateur n’est créé automatiquement. La clé `.secrets/jwt.key` est
aléatoire et ignorée par Git ; `init_secrets.py` préserve une clé déjà présente et
ne modifie pas `.env`. Connexion dans l’interface après création du compte.

Sur une instance dédiée à la démonstration, les données fictives peuvent être
chargées avec cette commande idempotente :

```powershell
docker compose exec backend python -m app.cli seed-demo --confirm-fictitious
```

```powershell
# Worker documentaire, après application autorisée des migrations
docker compose --profile documents up -d --wait document-worker
docker compose stop document-worker
docker compose --profile documents restart document-worker
# Qdrant expérimental, si nécessaire
docker compose --profile ai up -d qdrant
# Arrêt conservant les conteneurs et leurs volumes
docker compose stop
```

## Démarrage natif et tests

Voir [DEVELOPMENT.md](docs/DEVELOPMENT.md) pour les commandes complètes Python,
`npm.cmd`, PostgreSQL, migrations et tests. Aucune installation globale ni
modification système n’est nécessaire avec les outils déjà installés.

```powershell
# Backend, depuis la racine
py -3.11 -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.lock
.\backend\.venv\Scripts\python.exe scripts/prepare_test_database.py
.\backend\.venv\Scripts\python.exe scripts/run_backend_tests.py
Set-Location frontend
npm.cmd ci
npm.cmd test
npm.cmd run build
```

Sur cette machine, utiliser le chemin Python 3.11 indiqué dans
[DEVELOPMENT.md](docs/DEVELOPMENT.md) si `py` est un alias Windows inaccessible.

## Documentation

- [Cahier des charges](docs/CAHIER_DES_CHARGES.md) : faits terrain, périmètre et hypothèses.
- [Architecture](docs/ARCHITECTURE.md) : décisions, diagrammes et sécurité.
- [Règles métier](docs/BUSINESS_RULES.md) : invariants à implémenter et valider.
- [Roadmap du projet](docs/PROJECT_ROADMAP.md)
- [Bascule PostgreSQL et pgvector](docs/PHASE_2_3_REPORT.md)
- [Développement](docs/DEVELOPMENT.md) : Windows, Docker, tests et conventions.
- [Rapport Phase 0](docs/PHASE_0_REPORT.md) : résultats réellement exécutés.
- [Authentification](docs/AUTHENTICATION.md) : sessions, CSRF et permissions.
- [Récupération de connexion](docs/AUTH_LOGIN_FIX.md) : diagnostic et réinitialisation locale à saisie masquée.
- [Catalogue](docs/CATALOG.md) : modèle relationnel, conditionnements, codes et images.
- [Rapport Phase 1A](docs/PHASE_1A_REPORT.md) : livraison et vérifications actuelles.
- [Partenaires](docs/PARTNERS.md) : clients, fournisseurs, prix de référence et permissions.
- [Import/export](docs/IMPORT_EXPORT.md) : modèles, prévisualisation, confirmation et confidentialité.
- [Rapport Phase 1B](docs/PHASE_1B_REPORT.md) : résultats réels et mesure sur 4 001 produits.

## Confidentialité

`.env`, environnements virtuels, caches et documents privés sont exclus de Git.
`.env.example` indique les champs à renseigner et le format de l’URL PostgreSQL.
Conserver les secrets dans `.env`, dans `.secrets/` ou dans l’environnement du
service. Le stockage documentaire utilise le volume local privé.
Aucune donnée commerciale réelle, clé API ou identité client n’est incluse.
Les routes internes exigent une session active et les permissions serveur ;
`CUSTOMER` est limité à son profil jusqu’au futur espace B2B. Aucun historique
commercial, stock ou prix n’est inventé. Ne jamais versionner `.env`, `.secrets/`
ou les images réelles de `backend/storage/`.
