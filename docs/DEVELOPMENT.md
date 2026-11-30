# Guide de développement Windows

Toutes les commandes partent de `C:\Users\HP\StockPilot-AI`, sauf indication.
Ne pas modifier la politique PowerShell pour ce projet. Utiliser `npm.cmd` plutôt
que `npm` si `npm.ps1` est bloqué ; utiliser directement le Python du venv sans
activation de script.

## Outils et configuration

Python 3.11 recommandé, Node >= 22.12 (Node 24 installé), npm, Git et Docker
Desktop avec moteur Linux. Vérification :

```powershell
py -0p
node --version
npm.cmd --version
git --version
docker --version
docker compose version
docker info
```

Sur la machine de préparation, les alias Windows `python` et `py` sont
inaccessibles. L’interpréteur existant fonctionne avec ce chemin :

```powershell
$Python311 = "$env:LOCALAPPDATA\Python\pythoncore-3.11-64\python.exe"
& $Python311 --version
& $Python311 -m venv backend/.venv
```

Sur un autre poste : `py -3.11 -m venv backend/.venv`.
Ne pas installer d’outil global ni changer de paramètre système sans décision
explicite du développeur.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

La configuration backend lit `.env` à la racine, indépendamment du répertoire
courant. Les variables du processus priment. Vite charge aussi le `.env` racine ;
seules les variables `VITE_*` sont exposées au navigateur. Ne jamais placer de
secret dans une variable `VITE_*`.

Les identifiants présents dans `.env.example`, les valeurs de secours Compose et
la configuration backend sont fictifs et publics, réservés au développement local.
Conserver les véritables secrets dans `.env` ou les variables du processus.
Avant publication, contrôler `git diff --cached --name-only` et
`git check-ignore -v .env` ; `.env` ne doit jamais apparaître dans `git ls-files`.
Les exclusions Git ne retirent pas un fichier déjà indexé : vérifier le contenu
de l’index après toute modification des règles d’exclusion.

| Variable | Usage |
| --- | --- |
| `APP_ENV`, `LOG_LEVEL` | Environnement et niveau de logs backend |
| `DATABASE_URL` | URL PostgreSQL/Psycopg pour le démarrage natif |
| `POSTGRES_DB/USER/PASSWORD` | Configuration Compose et URL interne backend |
| `POSTGRES_PORT`, `BACKEND_PORT`, `FRONTEND_PORT` | Ports de l’hôte |
| `CORS_ORIGINS` | Tableau JSON d’origines explicites, sans wildcard |
| `VITE_API_BASE_URL` | `/api/v1` par défaut, appels via proxy de même origine |
| `API_PROXY_TARGET` | Backend natif visé par Vite, défaut `http://127.0.0.1:8000` |
| `NPM_REGISTRY` | Registre de téléchargement pendant le build Docker frontend |
| `MINIO_*`, `QDRANT_*` | Paramètres des services IA optionnels |

Dans Compose, l’URL backend est construite avec l’hôte `postgres`, indépendamment
de `DATABASE_URL` natif. Si `POSTGRES_PORT` ou les identifiants changent, adapter
`DATABASE_URL` pour le mode natif. Les identifiants insérés dans une URL doivent
être URL encodés ; les valeurs de développement évitent les caractères réservés.
Si le port natif du backend change, adapter `API_PROXY_TARGET`. Si l’interface
appelle directement l’API sur une autre origine, adapter `CORS_ORIGINS`.

## Mode Docker complet

```powershell
docker desktop start
docker compose config --quiet
docker compose --profile ai config --quiet
docker compose up --build -d --wait
docker compose ps
docker compose logs --tail 60 backend
```

Compose ne crée pas automatiquement des données métier. La baseline Alembic est
appliquée avant Uvicorn. Les volumes persistent après `docker compose down`.
Ne pas supprimer les volumes sans intention explicite de perdre leurs données.
Modifier le mot de passe `.env` ne modifie pas celui d’un volume PostgreSQL déjà
initialisé : utiliser une procédure de rotation appropriée.

## Mode natif avec PostgreSQL Docker

```powershell
docker compose up -d postgres --wait
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.lock
Set-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Dans un deuxième terminal, depuis la racine :

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Le serveur Vite utilise par défaut http://127.0.0.1:5173 et relaie `/api` vers
le backend. Swagger direct : http://127.0.0.1:8000/docs. Le lien Swagger du
dashboard est également relayé en Docker et en mode Vite.
Ne pas lancer le backend natif et le backend Docker simultanément sur le même port.

Si le registre npm principal est inaccessible, une installation via le miroir
public Yarn a été utilisée pendant la préparation, sans configuration globale :

```powershell
npm.cmd ci --registry=https://registry.yarnpkg.com
```

Pour Docker sur ce poste, définir aussi `NPM_REGISTRY=https://registry.yarnpkg.com`
dans `.env`. npm adapte les URL du registre canonique du lockfile au registre choisi ;
les archives sont vérifiées par leurs empreintes d’intégrité. Aucun identifiant
de registre n’est nécessaire.

## Tests

Depuis `backend/` :

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m alembic upgrade head --sql
# Avec une vraie base démarrée et les migrations appliquées
$env:RUN_DB_INTEGRATION = '1'
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:RUN_DB_INTEGRATION
```

Les tests standards simulent la réussite et l’échec de la vérification SQL ;
le test d’intégration activé vérifie une vraie base PostgreSQL et sa baseline.
Un test ignoré n’est pas un test passé. Les tests frontend vérifient API disponible
avec base indisponible, panne réseau, navigation future et validation du contrat.

Depuis `frontend/` :

```powershell
npm.cmd test
npm.cmd run typecheck
npm.cmd run build
```

Contrôle HTTP d’une stack active, depuis la racine :

```powershell
Invoke-RestMethod http://localhost:8000/api/v1/health
Invoke-RestMethod http://localhost:8000/api/v1/ready
Invoke-RestMethod http://localhost:5173/api/v1/health
Invoke-RestMethod http://localhost:5173/api/v1/ready
Invoke-WebRequest http://localhost:8000/docs -UseBasicParsing
```

Le script `scripts/verify-stack.ps1` automatise ces contrôles et vérifie l’HTML
frontend et OpenAPI. Si son exécution est bloquée, utiliser les commandes HTTP
ci-dessus sans changer la politique système. Une QA navigateur desktop/mobile
complète le build ; l’état réel est documenté dans le rapport.

## Services optionnels

```powershell
docker compose --profile ai up --build -d qdrant minio
Invoke-WebRequest http://localhost:6333/readyz -UseBasicParsing
Invoke-WebRequest http://localhost:9000/minio/health/live -UseBasicParsing
```

Console MinIO : http://localhost:9001. Services préparés pour les phases futures,
sans ingestion ni connexion applicative actuellement.
MinIO est compilé depuis une release source officielle figée, car les tags
historiques testés ne sont plus disponibles. Le premier build nécessite réseau,
CPU et temps supplémentaire ; il n’a pas été exécuté dans la validation Phase 0.
Le dépôt communautaire est archivé ; réévaluer ce choix avant exploitation.

## Migrations et conventions

Importer les futurs modèles dans `alembic/env.py`, puis :

```powershell
# Depuis backend, avec PostgreSQL disponible
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m 'add product catalog'
# Examiner upgrade/downgrade avant toute application
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Interface et documentation en français ; variables, fonctions et classes en
anglais. Schémas typés, validation aux frontières, règles métier dans les services,
requêtes dans les accès aux données. Ne pas mettre de logique métier dans un
composant React ou un prompt d’agent. Les montants futurs utilisent `Decimal`.
Chaque nouveau comportement métier sensible exigera des tests utiles, notamment
concurrence, autorisations et idempotence.

Évolution des dépendances : modifier les contraintes, résoudre dans un venv propre,
regénérer les verrous runtime/test sans inclure des outils inutiles au runtime,
et exécuter les vérifications avant livraison. Docker installe le verrou runtime
et `npm ci` installe le lockfile. Aucun commit ou push automatique.
