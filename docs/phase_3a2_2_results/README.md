# StockPilot AI · Preuves techniques 3A.2.2

Les fichiers [technical.json](technical.json), [fallback.json](fallback.json), [outage.json](outage.json), [resources.json](resources.json) et [validation.json](validation.json) décrivent la recette fictive. Les brouillons soumis au propriétaire sont dans un autre répertoire et n’ont jamais été montés dans cette recette.

## Reproduire les contrôles techniques

Sous Docker Desktop Linux et Compose v2, utiliser le projet `stockpilot-phase3a22`. Construire le tag `stockpilot-phase3a22-control:local` depuis la cible `control` de `services/ai/Dockerfile`. Le tag `stockpilot-phase3a22-business:local` pointe sur l’image métier qualifiée en 3A.2.1. Le service E5 reprend l’image locale d’encodage existante et exige des fichiers épinglés déjà présents. Les secrets fictifs et le registre hors PostgreSQL se trouvent sous `.cache/phase3a22/`.

```powershell
$env:COMPOSE_DISABLE_ENV_FILE = '1'
$lab = @('compose', '-p', 'stockpilot-phase3a22',
  '-f', 'ai_lab/configs/phase_3a1/compose.yml',
  '-f', 'ai_lab/configs/phase_3a2_2/compose.yml')
$root = (Get-Location).Path
New-Item -ItemType Directory -Force .cache/phase3a22/credentials,.cache/phase3a22/evidence,.cache/phase3a22/ledger | Out-Null
docker run --rm --network none --mount "type=bind,source=$root/ai_lab/phase_3a1,target=/recipe,readonly" --mount "type=bind,source=$root/ai_lab/phase_3a2_2,target=/retrieval-recipe,readonly" --mount "type=bind,source=$root/.cache/phase3a22/credentials,target=/credentials" --mount "type=bind,source=$root/.cache/phase3a22/ledger,target=/ledger" stockpilot-phase3a22-control:local python /retrieval-recipe/bootstrap.py keys
docker @lab up -d --wait postgres encoder
docker @lab run --rm --no-deps provision
docker @lab run --rm --no-deps extension-init
docker @lab run --rm --no-deps ai-migrate
docker @lab run --rm --no-deps business-init
docker @lab up -d --wait business ai
docker @lab run --rm --no-deps qualify python /retrieval-recipe/test_protocol_tools.py
docker @lab run --rm --no-deps qualify python -m unittest discover -s /contract-tests -p 'test_*.py' -v
docker @lab run --rm --no-deps qualify
docker @lab stop encoder
docker @lab run --rm --no-deps qualify python /retrieval-recipe/qualify.py fallback
docker @lab stop ai
docker @lab run --rm --no-deps qualify python /retrieval-recipe/qualify.py outage
docker @lab stop business postgres
```

Conserver le volume isolé ainsi que son registre de révocation courant. L’état de la base seul ne permet pas de rouvrir les requêtes après restauration.

## Comparaison après approbation

Valider le manifeste et les annotations avec `annotation.py`. L’administrateur de la recette soumet le manifeste approuvé au rôle d’indexation dans une recette autorisée pour la campagne. Utiliser le parcours `collect` de `compare.py` avec le moteur de retrieval privé, puis `measure` sur les dossiers obtenus et les échecs. Les helpers `development` et `validation` donnent les huit points de référence et les dix-huit hybrides au maximum.

Fixer avant lancement le même ordre de requêtes, la même chauffe, la méthode de relevé RSS, et les garde-fous de coût de la 3A.2.2 pour toutes les variantes. Enregistrer par variante les latences, refus, erreurs, repli et pic RSS relevé à l’extérieur, ainsi que tous les invariants de A/S applicables. Appeler `select` avec cette télémétrie, dans l’ordre de la grille. Rapporter séparément H et G et publier les incertitudes appariées. Sans candidat satisfaisant, la qualification scientifique reste ouverte. Les outils de comparaison n’acceptent que développement et validation. [Protocole et seuils](../PHASE_3A2_EVALUATION_PROTOCOL.md)
