# StockPilot AI

Plateforme intelligente multimodale et agentique de gestion commerciale et d’aide
à la décision, spécialisée dans les grossistes en fournitures scolaires et
bureautiques de Derb Omar, Casablanca.

Projet académique de cinquième année d’ingénierie Big Data et IA et de Master IA2.
L’objectif est une application exploitable sur le terrain ; la réutilisation dans
le projet d’innovation reste soumise aux règles académiques applicables.

## État actuel : Phase 0

**Implémenté :** API FastAPI versionnée, configuration, SQLAlchemy/PostgreSQL,
Alembic et baseline sans tables métier, logs avec identifiant de requête, erreurs
sanitisées, CORS local explicite, dashboard français responsive, états de santé
réels, navigation des modules futurs, tests et configuration Docker Compose.

**Prévu, non implémenté :** authentification JWT/RBAC, catalogue, stocks,
transactions commerciales, IA, espace B2B et application mobile. Le dashboard
n’affiche aucune statistique commerciale fictive. Aucun modèle IA ni compte
payant n’est requis. Cette version sert au développement local.

Les résultats d’exécution et limites de validation figurent dans
[le rapport Phase 0](docs/PHASE_0_REPORT.md).

## Architecture et stack

Monolithe modulaire Python 3.11, FastAPI, Pydantic Settings, SQLAlchemy 2,
Psycopg 3, Alembic et PostgreSQL 17. Interface React 19, TypeScript 5.9,
Vite 7 et Tailwind CSS 4. Tests Pytest et Vitest/Testing Library. Les versions
résolues sont enregistrées dans `backend/requirements*.lock` et
`frontend/package-lock.json` ; les contraintes de mise à jour restent séparées.

```mermaid
flowchart LR
    Browser[Navigateur] --> Web[React / Vite ou Nginx]
    Web -->|/api/v1| API[FastAPI]
    API --> Services[Services métier futurs]
    API --> DB[(PostgreSQL)]
    Services -.-> AI[Adaptateurs IA futurs]
    AI -.-> Q[(Qdrant optionnel)]
    AI -.-> M[(MinIO optionnel)]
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
infra/minio/                          Construction source optionnelle de MinIO
```

## Démarrage Windows avec Docker

Prérequis : Git, Docker Desktop avec moteur Linux opérationnel et Docker Compose.
Depuis la racine du dépôt, dans PowerShell :

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose config --quiet
docker compose up --build -d --wait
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

Les ports sont configurables dans `.env`. Compose attend PostgreSQL, applique
Alembic, démarre l’API et attend sa readiness avant le frontend. Le frontend
Docker est compilé et servi par Nginx, avec proxy vers le backend.

```powershell
# Services IA préparés, non utilisés par l’application actuelle
docker compose --profile ai up --build -d
# Arrêt conservant les données
docker compose down
```

## Démarrage natif et tests

Voir [DEVELOPMENT.md](docs/DEVELOPMENT.md) pour les commandes complètes Python,
`npm.cmd`, PostgreSQL, migrations et tests. Aucune installation globale ni
modification système n’est nécessaire avec les outils déjà installés.

```powershell
# Backend, depuis la racine
py -3.11 -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.lock
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -q
Set-Location ../frontend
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
- [Roadmap](docs/ROADMAP.md) : phases 0 à 10 et dépendances.
- [Développement](docs/DEVELOPMENT.md) : Windows, Docker, tests et conventions.
- [Rapport Phase 0](docs/PHASE_0_REPORT.md) : résultats réellement exécutés.

## Confidentialité

`.env`, environnements virtuels, caches et documents privés sont exclus de Git.
Les identifiants de `.env.example` sont des exemples de développement local.
Ils sont fictifs et publics, comme les valeurs de secours de Compose et du backend ;
ils ne doivent pas être réutilisés pour un service exposé ou en production.
Les véritables secrets doivent être définis uniquement dans `.env` ou l’environnement.
Aucune donnée commerciale réelle, clé API ou identité client n’est incluse.
L’autorisation backend et l’isolation des données clients seront des prérequis
avant toute ouverture des futurs modules métier.
