# Résultats de la Phase 3A.0

- [Synthèse JSON](summary.json) · Percentiles, volumes, débits, motifs de repli, qualité, échantillons PostgreSQL, ressources et recouvrement par bloc.
- [Traces CSV](requests.csv) · Durée client, cadence programmée pour le stock, profil SQL et résultats classés. Chaque identifiant relie une ligne au profil synthétique.
- [Correctif intermédiaire](early-release.json) · Diff exact du premier essai, archivé pour reproduire la mesure. Il libère le pool et relit toutes les désignations. Le code du dépôt retient la variante qui évite cette double lecture en l’absence de référence.
- [Test d’arrêt E5](fault.json) · Repli HTTP et contrôle SQL des stocks fictifs après campagne.
- [Environnement et empreintes](execution.json) · Image de chaque service, ressources matérielles, corpus utilisés et empreintes du code et des traces.
- [Rapport et verdict](../PHASE_3A0_REPORT.md).

## Reproduction en recette isolée

La campagne utilise les images locales déjà qualifiées de 2C.1 pour le backend et l’OCR, le même encodeur E5 CPU que 2B et l’image pgvector identifiée par digest dans la configuration. Le service d’encodage vérifie les fichiers E5 contre le registre 2B. Le catalogue provient du manifeste synthétique de 2A.3 et les stocks sont des soldes fictifs de 20 unités par produit dans un dépôt fictif. Les PDF numérisés de la fixture Documents v1 sont copiés en mémoire et différenciés par un commentaire PDF, afin que la déduplication ne supprime pas la charge. Les sources des fixtures restent intactes.

Utiliser un dossier de sortie neuf et le seul projet `stockpilot-phase3a0`. Les montages `PHASE3A0_APP_DIR` et `PHASE3A0_OUTPUT_DIR` permettent de rejouer les trois états sans toucher aux sources courantes. Préparer trois copies du répertoire `backend/app` avec le commit initial, le commit initial plus le diff JSON appliqué sur la copie, et l’état corrigé. Laisser PostgreSQL, OCR et E5 en place entre les états. Recréer seulement l’API de recette pour chacun et garder les mêmes limites.

```powershell
$env:COMPOSE_DISABLE_ENV_FILE = '1'
$lab = @('compose', '-p', 'stockpilot-phase3a0', '-f', 'ai_lab/configs/phase_3a0/compose.yml')
$env:PHASE3A0_OUTPUT_DIR = (New-Item -Force -ItemType Directory '.cache/phase3a0-replay').FullName
docker @lab up -d --no-build --pull never --wait postgres catalog-encoder
docker @lab run --rm --no-deps lab python -m campaign seed
# Renseigner PHASE3A0_APP_DIR avec la copie app correspondant à l’état choisi.
# Refaire les trois commandes suivantes avec before, after, puis deferred.
$env:PHASE3A0_RUN = 'before'
docker @lab up -d --no-build --pull never --wait --no-deps --force-recreate backend
docker @lab up -d --no-build --pull never --no-deps document-worker
docker @lab run --rm --no-deps lab python -m campaign $env:PHASE3A0_RUN
& backend/.venv/Scripts/python.exe ai_lab/phase_3a0/export.py $env:PHASE3A0_OUTPUT_DIR .cache/phase3a0-replay/exports
docker @lab stop backend document-worker catalog-encoder postgres
```

Trois blocs de 100 requêtes stock par profil A/B/C/D. Le stock est ensuite agrégé par profil sur 300 observations. Les vagues stock utilisent une cadence ouverte de 55 ms entre émissions prévues. Le catalogue combine quatre clients à boucle fermée en C/D et des séries de 300 demandes à concurrence 1, 2 et 4 hors charge OCR. Chaque variante charge le même index et bénéficie d’une chauffe avec preuve sur 12 requêtes. Les traces sont capturées côté client et côté recette. Les percentiles utilisent le rang supérieur sur les réponses 200, avec codes et échecs rapportés séparément. Aucun corpus ni résultat de la Phase 2D ne participe à ces mesures.

[Configuration Compose](../../ai_lab/configs/phase_3a0/compose.yml) · [Générateur de charge](../../ai_lab/phase_3a0/campaign.py) · [Sondes](../../ai_lab/phase_3a0/observe.py) · [Export](../../ai_lab/phase_3a0/export.py)
