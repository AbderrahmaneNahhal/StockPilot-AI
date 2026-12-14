# StockPilot AI · Reproduire la recette 3A.1

Exécuter depuis la racine du dépôt avec Docker Desktop en mode conteneurs Linux et Compose v2. Les commandes ciblent le projet `stockpilot-phase3a1`. Les identités et les fichiers produits localement résident sous `.cache/phase3a1/`. Réutiliser les identités existantes avec leur volume dédié. Sur cette machine, Docker disposait de 12 vCPU et 7,66 Gio de RAM.

## Construire et démarrer le service IA seul

La cible `control` s’appuie sur une image CPython 3.11 épinglée et crée `/opt/venv` à partir de `services/ai/requirements.lock`. L’image PostgreSQL 17/pgvector épinglée doit être disponible dans Docker avant le lancement.

```powershell
$env:COMPOSE_DISABLE_ENV_FILE = '1'
$lab = @('compose', '-p', 'stockpilot-phase3a1', '-f', 'ai_lab/configs/phase_3a1/compose.yml')
docker build --target control -f services/ai/Dockerfile -t stockpilot-phase3a1-control:local .
docker pull pgvector/pgvector@sha256:b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd
New-Item -ItemType Directory -Force .cache/phase3a1/credentials, .cache/phase3a1/evidence | Out-Null
$root = (Get-Location).Path
docker run --rm --network none `
    --mount "type=bind,source=$root/ai_lab/phase_3a1,target=/recipe,readonly" `
    --mount "type=bind,source=$root/.cache/phase3a1/credentials,target=/credentials" `
    stockpilot-phase3a1-control:local python /recipe/recipe.py keys
docker @lab up -d --wait postgres
docker @lab run --rm --no-deps provision
docker @lab run --rm --no-deps ai-migrate
docker @lab up -d --no-deps --wait ai
docker @lab exec -T ai python -c "import urllib.request as u; print(u.urlopen('http://127.0.0.1:8000/health').read()); print(u.urlopen('http://127.0.0.1:8000/ready').read())"
```

En dehors du conteneur, le même point d’entrée est `uvicorn ai_service.main:app` dans un environnement Python 3.11 avec les dépendances verrouillées. Ajouter la racine du dépôt et `services/ai` au `PYTHONPATH`. Il faut une base IA de recette déjà migrée, joignable depuis le processus, ainsi que les deux fichiers configurés ci-dessous.

| Paramètre | Valeur de recette ou défaut |
| --- | --- |
| `SPO_AI_DB_HOST`, `SPO_AI_DB_PORT` | `postgres` dans Compose, port `5432`. Le processus cible `stockpilot_ai` en tant que `stockpilot_ai_runtime`. |
| `SPO_AI_DB_PASSWORD_FILE`, `SPO_AI_ANSWER_PUBLIC_KEY` | Chemins requis du mot de passe applicatif IA et de la clé publique Ed25519 de délégation Business → IA. |
| `SPO_AI_MIGRATION_PASSWORD_FILE` | Chemin du mot de passe réservé au seul job de migration. |
| `SPO_AI_MAX_INFLIGHT`, `SPO_AI_BODY_TIMEOUT_SECONDS` | 2 admissions et délai de lecture 1 s. Corps maximal de 16 Kio. |
| `SPO_AI_E5_URL`, `SPO_AI_LLM_URL`, `SPO_AI_RERANKER_URL` | Paramètres facultatifs des futures interfaces. La fixture ne contacte aucun moteur. |
| `AI_ANSWER_MODE`, `APP_ENV` | Défaut `disabled`. Modes de la recette `http` et `in_process` avec `APP_ENV=test`. |
| `SPO_GATEWAY_AI_ORIGIN`, `SPO_GATEWAY_SIGNING_KEY_FILE` | Origine privée `http://ai:8000` et chemin de la clé privée du seul émetteur métier. |
| `SPO_GATEWAY_TIMEOUT`, `SPO_GATEWAY_CONCURRENCY` | Délai 1,5 s et deux appels en vol par processus métier. |

## Qualifier le parcours comparé et arrêter

La cible `business-recipe` utilise l’image locale `stockpilot-phase2c1-backend:latest` de la recette précédente. Le Dockerfile de fondation et les volumes de cette exécution se limitent au projet 3A.1. Le harnais temporaire est le seul conteneur de test doté des accès nécessaires pour essayer les refus des deux bases.

```powershell
docker build --target business-recipe -f services/ai/Dockerfile -t stockpilot-phase3a1-business:local .
docker @lab run --rm --no-deps business-init
docker @lab --profile compare up -d --no-deps --wait business business-local
docker @lab run --rm --no-deps qualify python -m unittest discover -s /contract-tests -p 'test_*.py' -v
docker @lab run --rm --no-deps qualify
docker @lab stop ai
docker @lab run --rm --no-deps qualify python /recipe/qualify.py --failure
docker @lab stop business business-local postgres
docker @lab ps -a
```

Le lancement complet produit les réponses et les schémas sous `.cache/phase3a1/evidence/`. Les relevés Docker accompagnent les tests et sont des instantanés. L’arrêt garde les conteneurs arrêtés et le volume dédié disponible pour une nouvelle qualification.

## Preuves conservées

| Fichier | Contenu |
| --- | --- |
| [starting-inventory.json](starting-inventory.json) | Inventaire initial des modifications et références de conservation. |
| [qualification.json](qualification.json) | Contrats comparés, contrôles HTTP et SQL, saturation, empreintes commerciales et 120 paires de mesures. |
| [outage.json](outage.json) | Comportement après l’arrêt réel de l’IA. |
| [resources.json](resources.json) | Ressources, images, plafonds et absence de publication de ports. |
| [schema-request.json](schema-request.json), [schema-response.json](schema-response.json) | Schémas JSON v1 extraits des modèles exécutés. |
| [validation.json](validation.json) | Comptes de tests, préservation et empreintes des preuves. |
