# StockPilot AI · Preuves et recette 3A.2.1

| Fichier | Contenu |
| --- | --- |
| [full.json](full.json) | Sécurité HTTP, permissions, parité v2, conversion, absence d’écriture et mesure du trajet outil. |
| [snapshot.json](snapshot.json) | Lecture pendant une écriture concurrente contrôlée sur la fixture. |
| [restart.json](restart.json) | Rejeu du même nonce après redémarrage réel du Business Service. |
| [compatibility.json](compatibility.json) | Parité v1 et coût local de vérification JWS. |
| [outage.json](outage.json) | Façade et stock métier après arrêt IA. |
| [resources.json](resources.json) | Instantané des ressources et plafonds des quatre conteneurs. |
| [validation.json](validation.json) | Comptes de tests, empreintes et statut de la recette. |

## Reproduction

Depuis la racine du dépôt sous Docker Desktop Linux et Compose v2. Préparer deux tags locaux depuis `services/ai/Dockerfile` avec `docker build`. Employer la cible `control` pour `stockpilot-phase3a21-control:local` et `business-recipe` pour `stockpilot-phase3a21-business:local`. La cible métier réutilise l’image locale de recette 2C.1. Pour les régressions, construire `stockpilot-phase3a21-regression:local` depuis `ai_lab/phase_3a2_1/regression.Dockerfile`. Les trois réseaux privés ont des sous-réseaux dédiés, modifiables par `SPO_3A21_AI_SUBNET`, `SPO_3A21_BUSINESS_SUBNET` et `SPO_3A21_CONTROL_SUBNET`.

```powershell
$env:COMPOSE_DISABLE_ENV_FILE = '1'
$lab = @('compose', '-p', 'stockpilot-phase3a21',
  '-f', 'ai_lab/configs/phase_3a1/compose.yml',
  '-f', 'ai_lab/configs/phase_3a2_1/compose.yml')
New-Item -ItemType Directory -Force .cache/phase3a21/credentials, .cache/phase3a21/evidence | Out-Null
$root = (Get-Location).Path
docker run --rm --network none --mount "type=bind,source=$root/ai_lab/phase_3a1,target=/recipe,readonly" --mount "type=bind,source=$root/.cache/phase3a21/credentials,target=/credentials" stockpilot-phase3a21-control:local python /recipe/recipe.py keys
docker @lab up -d --wait postgres
docker @lab run --rm --no-deps provision
docker @lab run --rm --no-deps ai-migrate
docker @lab run --rm --no-deps business-init
docker @lab --profile compare up -d --no-deps --wait business business-local ai
docker @lab run --rm --no-deps qualify
docker @lab run --rm --no-deps qualify python /tools-recipe/qualify.py compatibility
docker @lab run --rm --no-deps qualify python -m unittest discover -s /contract-tests -p 'test_*.py' -v
docker @lab run --rm --no-deps business-init python /tools-recipe/snapshot_case.py
docker @lab run --rm --no-deps regression
```

L’essai de redémarrage lance `qualify.py restart` dans un conteneur temporaire. Dès l’écriture de `restart-ready` dans le dossier de preuves de cette exécution, redémarrer `business` avec `docker @lab restart -t 1 business`. Créer le marqueur `restart-done` dès la fin de cette commande. Le fonds PostgreSQL reste disponible. Le harnais refuse le replay du nonce puis accepte un nouvel appel. Effectuer ce test avec des marqueurs de synchronisation propres à la tentative.

```powershell
docker @lab stop ai
docker @lab run --rm --no-deps qualify python /tools-recipe/qualify.py outage
docker @lab stop business business-local postgres
docker @lab ps -a
```

Les identités privées, traces brutes de test et résultats intermédiaires de régression restent sous `.cache/phase3a21/`. Le volume de recette est conservé.
