# Rapport de livraison — Phase 0

Date : 30 novembre 2026. Périmètre : initialisation et infrastructure uniquement.

## 1. Travail réalisé

Création du backend FastAPI, de l’interface React française, de la configuration
PostgreSQL/SQLAlchemy et Alembic, des tests et de la documentation. La stack Docker
standard a été construite et démarrée avec succès. Les trois conteneurs restent
actifs pour consultation locale. L’aperçu Vite temporaire a été arrêté.

Les futurs modules de navigation affichent explicitement « À venir » et leur phase.
Aucune donnée commerciale, authentification métier, opération de stock ou IA n’est
présentée comme implémentée. Aucune clé API ni donnée réelle n’a été ajoutée.

## 2. Architecture mise en place

Monolithe modulaire FastAPI sous `/api/v1`, SPA React et PostgreSQL unique.
Configuration et logs dans `core`, accès SQL dans `db`, routes et contrats dans
`api/v1`. Les futurs services métier/IA ont des frontières documentées, sans
classes ou modèles factices. Alembic dispose d’une migration baseline vide côté
métier et de la table technique `alembic_version`.

Docker : PostgreSQL persistant, backend non root, build frontend servi par Nginx.
Proxy de même origine et démarrage ordonné par healthchecks. Réseaux séparés
`internal`, `web` et `host_access` ; publication des ports sur localhost uniquement.
Qdrant et MinIO sont préparés sous le profil optionnel `ai`, sans activation.
Les choix et diagrammes sont dans [ARCHITECTURE.md](ARCHITECTURE.md).

## 3. Fichiers créés et modifiés

Le dépôt initial ne contenait aucun fichier suivi ni modification utilisateur.
Tous les fichiers livrables sont nouveaux ; aucun fichier préexistant supprimé.
Inventaire complet en fin de rapport. Le `.env` local, le venv Python, les caches,
`node_modules` et les builds sont ignorés par Git.

## 4. Technologies et versions constatées

| Technologie | Version effectivement utilisée |
| --- | --- |
| Python natif | 3.11.9 |
| Node.js natif / npm natif | 24.15.0 / 11.12.1 |
| Git | 2.54.0.windows.1 |
| Docker Engine / Compose | 29.9.2 / 5.6.1 |
| FastAPI / Uvicorn | 0.165.0 / 0.55.0 |
| Pydantic / Pydantic Settings | 2.14.4 / 2.16.3 |
| SQLAlchemy / Psycopg | 2.0.58 / 3.3.9 |
| Alembic | 1.20.1 |
| PostgreSQL réel | 17.12, image `postgres:17-alpine` |
| React / React DOM | 19.3.1 / 19.3.1 |
| TypeScript / Vite | 5.9.3 / 7.3.8 |
| Tailwind CSS | 4.3.5 |
| Vitest / Pytest | 5.1.2 / 9.2.0 |
| HTTPX de test | 0.29.0 |

Les dépendances transitives exactes sont dans `backend/requirements.lock`,
`backend/requirements-dev.lock` et `frontend/package-lock.json`.
Les images Python 3.11, Node 24 et Nginx stable ont été résolues et construites
par Docker ; leurs tags de base restent volontairement actualisables.
Qdrant 1.17.0 : manifeste de l’image vérifié, service non démarré.
MinIO : recette source figée sur `RELEASE.2025-10-15T17-29-55Z`, non construite.
LangChain/LangGraph/MCP, OCR, modèles visuels, scikit-learn et Flutter non installés.

## 5. Commandes exactes pour démarrer sous Windows

Depuis PowerShell :

```powershell
Set-Location C:\Users\HP\StockPilot-AI
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker desktop start
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
```

Le `.env` local préparé utilise `NPM_REGISTRY=https://registry.yarnpkg.com`,
car le registre principal est inaccessible sur ce poste. Conserver cette valeur
pour reconstruire ici ; elle n’est pas une configuration système ou globale.

```powershell
Invoke-RestMethod http://localhost:8000/api/v1/health
Invoke-RestMethod http://localhost:8000/api/v1/ready
Invoke-RestMethod http://localhost:5173/api/v1/health
Invoke-RestMethod http://localhost:5173/api/v1/ready
# Arrêt sans suppression des données
docker compose down
```

Pour un démarrage natif, les commandes complètes, le chemin du Python 3.11 et les
migrations sont dans [DEVELOPMENT.md](DEVELOPMENT.md). Utiliser `npm.cmd` et le
Python du venv directement, sans activation de scripts PowerShell.

## 6. URLs locales

| Service | URL |
| --- | --- |
| Dashboard | http://localhost:5173 |
| Swagger direct | http://localhost:8000/docs |
| Swagger via frontend | http://localhost:5173/docs |
| ReDoc | http://localhost:8000/redoc |
| OpenAPI | http://localhost:8000/openapi.json |
| Liveness | http://localhost:8000/api/v1/health |
| Readiness PostgreSQL | http://localhost:8000/api/v1/ready |

## 7. Résultats réels des vérifications

| Vérification exécutée | Résultat |
| --- | --- |
| `python -m pytest -q` avec `RUN_DB_INTEGRATION=1`, depuis le venv backend | **7 tests passés**, aucun ignoré ; 1 avertissement de dépréciation |
| Pytest avant disponibilité PostgreSQL, sans intégration | 6 passés, 1 ignoré explicitement |
| `python -m pip check` | Aucune dépendance incompatible signalée |
| `python -m alembic upgrade head --sql` | SQL généré sans erreur |
| `python -m alembic current` sur vraie base | `0001_baseline (head)` |
| `npm.cmd test` | **5 tests passés**, 2 fichiers, avec Vitest 5.1.2 |
| `npm.cmd run typecheck` | Compilation TypeScript sans erreur |
| `npm.cmd run build` | Build production réussi, natif et dans Docker |
| `npm.cmd audit` via registre Yarn | **0 vulnérabilité signalée** après mise à jour de Vitest |
| `docker compose config --quiet` | Configuration standard valide |
| `docker compose --profile ai config --quiet` | Configuration optionnelle valide, sans exécution des services IA |
| `docker compose up --build -d --wait` | Images standard construites, 3 services sains |
| HTTP backend health / ready / docs / openapi | 200 sur les quatre URLs |
| HTTP frontend /, proxy health / ready / docs / openapi | 200 sur les cinq URLs |
| Requête réelle `SELECT version()` | PostgreSQL 17.12 confirmé |
| Arrêt réel PostgreSQL, API conservée | health **200**, ready **503** avec `not_ready/down` |
| Redémarrage réel PostgreSQL | ready revenu à **200**, `ready/up` |
| Inspection Chrome desktop | Dashboard affiché, API connectée, PostgreSQL disponible, actualisation manuelle confirmée |
| Inspection Chrome responsive 400 px | Mise en page sans débordement observé sur les vues contrôlées, menu mobile ouvert et refermé par navigation |
| Navigation Chrome | Produits « À venir » et retour au dashboard vérifiés |
| Contrôle Git des exclusions | `.env`, venv, node_modules, dist et caches bien ignorés |
| Recherche ciblée de signatures de clés privées/API dans les sources | Aucun résultat ; ce contrôle ciblé n’est pas un audit de sécurité exhaustif |

Les tests backend couvrent l’indépendance de la liveness, readiness positive et
négative simulées, CORS restrictif, OpenAPI/Swagger, erreurs et logs sanitisés,
puis une vraie connexion PostgreSQL et la baseline. Les tests frontend couvrent
API disponible avec base indisponible, panne réseau, contrat JSON et navigation.
Le script PowerShell de vérification est fourni ; les contrôles HTTP équivalents
ont été exécutés individuellement, sans contourner la politique de scripts.
Le contrôle mobile utilise l’émulation Chrome, pas un téléphone physique.

## 8. Problèmes rencontrés et limites

- Alias Windows Python inutilisables : interpréteur 3.11 existant trouvé et utilisé
  par chemin complet. Aucun Python global installé.
- `npm.ps1` bloqué : utilisation de `npm.cmd`, sans modification de politique.
- Registre npm principal inaccessible : téléchargement par miroir Yarn, registre
  Docker configurable. Empreintes npm conservées dans le lockfile.
- Vitest initial présentait trois alertes : mise à jour vers 5.1.2, tests et audit
  réexécutés avec succès. Le correctif d’import de configuration TypeScript a été
  appliqué après ce changement de version.
- Résolution esbuild bloquée dans la sandbox Windows : tests/build exécutés avec
  l’autorisation d’exécution nécessaire, sans modifier le système.
- Docker Desktop initialement arrêté : application existante démarrée. La base
  uniquement sur réseau `internal` n’exposait pas son port sur cet environnement :
  réseau `host_access` ajouté, puis connexion native PostgreSQL confirmée.
- Le navigateur intégré était indisponible. Le contrôle initial de Chrome a été
  refusé automatiquement pour risque d’exposition d’un onglet privé sans rapport.
  Après autorisation explicite de l’utilisateur, un onglet local dédié a été
  ouvert et le contrôle desktop/mobile a pu être réalisé.
- Un avertissement Starlette indique la future dépréciation de HTTPX pour
  TestClient. Les sept tests passent ; une migration de l’outil de test pourra
  accompagner une prochaine mise à jour de dépendances.
- Les tags MinIO historiques testés sont indisponibles. La recette source suit
  [la release officielle](https://github.com/minio/minio/releases/tag/RELEASE.2025-10-15T17-29-55Z).
  Le [dépôt communautaire est archivé](https://github.com/minio/minio) : support
  et alternative S3 à réévaluer avant intégration terrain. Le build source MinIO
  et l’exécution Qdrant ne font pas partie des validations réalisées.

Aucun blocage restant pour l’exécution de la stack standard Phase 0.

## 9. État des critères d’acceptation

| Critère demandé | État |
| --- | --- |
| Backend démarrable | Validé en natif et dans Docker |
| Swagger accessible | Validé HTTP, direct et via proxy |
| Endpoints de santé fiables | Validés par tests et panne PostgreSQL réelle |
| PostgreSQL connecté | Validé par SQL réel et intégration Pytest |
| Alembic configuré | Baseline réellement appliquée et vérifiée |
| Frontend fonctionnel et responsive | Build et contrôles Chrome desktop/400 px validés sur les vues contrôlées |
| Frontend connecté au backend | Proxy HTTP réel et états affichés dans Chrome confirmés |
| Docker Compose opérationnel | 3 services standard construits et sains |
| Tests essentiels | 7 backend et 5 frontend passés |
| Documentation | README et six documents docs présents, dont ce rapport |
| Aucun secret réel ajouté à Git | Aucune clé réelle utilisée ; secrets d’exemple locaux et exclusions vérifiées |

Phase 0 livrée et vérifiée pour la stack standard, avec les limites optionnelles
MinIO/Qdrant et de couverture visuelle précisées ci-dessus.

## 10. État Git

Branche `main`, sans commit initial. Remote `origin` conservé :
`https://github.com/AbderrahmaneNahhal/StockPilot-AI.git`.
Git indique `origin/main [gone]` dans les références locales ; aucun fetch,
commit, ajout à l’index ou push effectué. Les fichiers livrables sont non suivis
et restent disponibles pour revue. Le dépôt n’a pas été réinitialisé ni imbriqué.

## 11. Prochaine étape recommandée

Faire valider par le grossiste unités/facteurs de conditionnement, règles de
réservation, contrôle des retours et matrice des rôles. Concevoir ensuite la
Phase 1 avec authentification/RBAC, catalogue et premier mouvement de stock
transactionnel/idempotent. Aucune Phase 1 n’a été commencée automatiquement.

## Inventaire des livrables

61 fichiers nouveaux :

```text
.env.example
.gitignore
README.md
backend/.dockerignore
backend/Dockerfile
backend/alembic.ini
backend/alembic/env.py
backend/alembic/script.py.mako
backend/alembic/versions/0001_technical_baseline.py
backend/app/__init__.py
backend/app/ai/README.md
backend/app/api/v1/health.py
backend/app/api/v1/router.py
backend/app/core/config.py
backend/app/core/errors.py
backend/app/core/logging.py
backend/app/db/base.py
backend/app/db/session.py
backend/app/main.py
backend/app/modules/README.md
backend/pyproject.toml
backend/requirements-dev.lock
backend/requirements-dev.txt
backend/requirements.lock
backend/requirements.txt
backend/tests/test_database_integration.py
backend/tests/test_health.py
data/README.md
docker-compose.yml
docs/ARCHITECTURE.md
docs/BUSINESS_RULES.md
docs/CAHIER_DES_CHARGES.md
docs/DEVELOPMENT.md
docs/PHASE_0_REPORT.md
docs/ROADMAP.md
frontend/.dockerignore
frontend/Dockerfile
frontend/index.html
frontend/nginx.conf
frontend/package-lock.json
frontend/package.json
frontend/public/favicon.svg
frontend/src/App.test.tsx
frontend/src/App.tsx
frontend/src/components/StatusBadge.tsx
frontend/src/features/navigation.ts
frontend/src/hooks/useSystemStatus.ts
frontend/src/layouts/AppLayout.tsx
frontend/src/main.tsx
frontend/src/pages/ComingSoon.tsx
frontend/src/pages/Dashboard.tsx
frontend/src/services/api.test.ts
frontend/src/services/api.ts
frontend/src/styles.css
frontend/src/test/setup.ts
frontend/src/types/system.ts
frontend/tsconfig.json
frontend/vite.config.ts
infra/minio/Dockerfile
mobile/README.md
scripts/verify-stack.ps1
```

