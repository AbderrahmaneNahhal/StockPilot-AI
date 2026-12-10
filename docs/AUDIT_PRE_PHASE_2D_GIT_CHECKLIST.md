# StockPilot AI · Checklist Git avant publication

**8 décembre 2026 · NO-GO pour la livraison complète en l’état.** `HEAD`, le suivi local `origin/main` et la référence distante lue concordent sur `b92e6bbfa9a6bfa8186f014b11accf0095544800`. Aucun fichier n’était préparé. L’audit a commencé avec 22 fichiers suivis modifiés et 268 non suivis candidats, soit 290 chemins et **28 080 796 octets** de contenu de travail. Cette taille mesure le contenu des fichiers candidats avant les rapports d’audit. La taille du pack Git dépendra de sa compression et de l’historique. [Rapport](AUDIT_PRE_PHASE_2D.md) · [Registre](AUDIT_PRE_PHASE_2D_FINDINGS.json)

## Contrôle de publication

- Fermer AUD-01 et AUD-02 et refaire les tests de publication après correction. Les autorisations de déploiement et de traitement de données réelles suivent leurs propres critères.
- Revoir les chemins modifiés après le présent inventaire. Valider les motifs Git, les exemples d’environnement, l’absence de contenu privé et les trois nouveaux rapports d’audit.
- Conserver les corpus synthétiques, les manifestes, les scripts, les tests et les résultats qui permettent les recalculs. Les trois plus gros résultats sont des prédictions ou observations auditables. Leur taille représente un coût assumé du lot scientifique.
- Vérifier l’index avant et après l’ajout sélectif. Examiner le diff soigneusement avant le commit. Les instructions sont proposées pour la suite et n’ont pas été exécutées pendant l’audit.

| Fichiers les plus volumineux | Octets | Usage |
| --- | ---: | --- |
| `docs/phase_2c_results/observations.json` | 9 156 969 | Mesures appariées ligne à ligne et reconstruction des écarts. |
| `docs/phase_2b_results/comparaison.json` | 6 958 633 | Candidats, conflits et décisions sur les tests antérieurs. |
| `docs/phase_2a_2_results/comparaison.json` | 2 855 944 | Compteurs par pièce, configurations, mesures et qualification VLM. |
| `docs/phase_2c_results/comparaison.json` | 652 102 | Agrégats, vérification des seuils et empreintes sélectionnées. |
| `docs/phase_2a_3_results/matching.json` | 518 655 | Alignement et résultats constatés avant/après OCR. |

La clé `git_inventory.files` donne l’état et la taille de chacun des 290 chemins. Le lot représente environ **28,21 Mo** avec les trois rapports d’audit, avant les corrections éventuelles. [Inventaire machine](AUDIT_PRE_PHASE_2D_FINDINGS.json)

## Contrôles de contenu

363 fichiers texte suivis ou candidats ont été examinés par motif. Aucun emplacement candidat n’a déclenché les motifs de clé privée, de jeton JWT littéral ou de jeton fournisseur. Les alertes d’identifiants textuels se rapportent à des noms de variables et valeurs fictives, dont la base de démonstration isolée. Seules les positions et catégories figurent ici.

| Emplacement | Catégorie | Traitement |
| --- | --- | --- |
| `ai_lab/configs/documents-demo.env` ligne 3 | Identifiant fixe de base fictive | Démo avec port loopback et DB isolée. Basculer vers un secret injecté avant partage d’une instance. |
| `docker-compose.yml` lignes 23, 44 et 80, `backend/app/core/config.py` lignes 20 et 25 | Valeurs de secours ou variables de paramètres | Informations de développement et références d’environnement. Vérifier la présence d’un secret injecté dans tout profil déployé. |
| `ai_lab/scripts/matching_fixtures.py` ligne 100, `scripts/prepare_document_demo.py` lignes 12 et 40 | Connexion et comptes isolés | Configuration reproductible, comptes de test générés dans `.cache` et ignorés. |
| `docs/PHASE_2A_3_REPORT.md` ligne 259, `docs/PHASE_2B_REPORT.md` ligne 335 | Exemples de connexion de recette | Conserver comme exemples locaux. Toute valeur réelle doit passer par un fichier privé ignoré. |
| `.env.example` et anciens scripts de recette suivis | Paramètres fictifs ou exemples | Candidats au contrôle continu des secrets. Un scan par motifs ne certifie pas l’historique complet. |

Les neuf captures candidates ont été inspectées. Elles montrent les fixtures fictives et des états fonctionnels. Les 31 PDF candidats se trouvent sous le répertoire synthétique. Les images candidates ont été ouvertes et contrôlées pour l’EXIF GPS. Les modèles XLSX suivis sont des fixtures d’import. Les résultats et comparaisons publiables ne contiennent que des stimuli et observations synthétiques vérifiés. Les fichiers en dehors du périmètre de scan, en particulier un futur export terrain ou une capture d’un environnement réel, demandent leur propre revue.

## Fichiers à exclure

- Fichiers `.env` et variantes privées, clés et certificats, `.secrets/`, jetons et configurations locales de comptes Chromium. Le fichier fictif `ai_lab/configs/documents-demo.env` fait exception au lot de recette contrôlé.
- `.cache/`, `backend/storage/`, `data/private/`, `data/backups/`, `ai_lab/datasets/{private,raw,processed}/`, bases de test, traces API non nettoyées, sauvegardes PostgreSQL et documents ou photos commerciaux.
- `ai_lab/models/`, `ai_lab/results/`, `ai_lab/wheels/`, caches Hugging Face, poids et checkpoints, dont `.pt`, `.pth`, `.bin`, `.safetensors`, `.gguf`, ainsi que tous les venvs, `node_modules/` et `dist/`.
- Les trois archives `AUDIT_PHASE_*.zip` à la racine déjà ignorées. Garder les fichiers éditables de rapport dans Git. Exclure les autres archives privées, dumps déplacés et journaux hors des répertoires normaux.

`.gitignore` exclut les emplacements normaux, ce qui a été confirmé par `git check-ignore --no-index`. Des sentinelles `.safetensors`, `.sql` et `.zip` à la racine restaient éligibles. Ajouter des motifs ciblés pour `*.pt`, `*.pth`, `*.safetensors`, `*.ckpt`, `*.gguf`, `.huggingface/`, `*.pgdump` et les dossiers d’archives locales. Les sources SQL de banc d’essai et d’éventuels binaires légitimes demandent des exceptions ciblées. La checklist ne change pas `.gitignore`.

## Commandes proposées après levée du NO-GO

Depuis la racine sous PowerShell. Relire les chemins modifiés après l’inventaire et ajouter séparément les corrections approuvées. Le bloc recensé ci-dessous contient exactement les 290 chemins initiaux.

```powershell
git status --short
git diff --check
$AuditDoc = (Resolve-Path 'docs/AUDIT_PRE_PHASE_2D_GIT_CHECKLIST.md').Path
$AuditLines = [System.IO.File]::ReadAllLines($AuditDoc)
$AuditFirst = [Array]::IndexOf($AuditLines, '<!-- BEGIN_PATHS -->')
$AuditLast = [Array]::IndexOf($AuditLines, '<!-- END_PATHS -->')
if ($AuditFirst -lt 0 -or $AuditLast -le $AuditFirst) { throw 'Inventaire absent' }
$AuditPaths = @($AuditLines[($AuditFirst + 2)..($AuditLast - 2)])
if ($AuditPaths.Count -ne 290) { throw 'Inventaire modifié, vérifier les chemins' }
$AuditPaths += @('docs/AUDIT_PRE_PHASE_2D.md', 'docs/AUDIT_PRE_PHASE_2D_FINDINGS.json', 'docs/AUDIT_PRE_PHASE_2D_GIT_CHECKLIST.md')
$AuditLocal = (New-Item -ItemType Directory -Force '.cache/audit-pre-2d').FullName
$AuditPathspec = Join-Path $AuditLocal 'paths-to-stage.txt'
[System.IO.File]::WriteAllLines($AuditPathspec, [string[]]$AuditPaths, [System.Text.UTF8Encoding]::new($false))
git --literal-pathspecs add --pathspec-from-file="$AuditPathspec"
if ($LASTEXITCODE) { throw 'Ajout sélectif en échec' }
git diff --cached --check
git diff --cached --stat
git diff --cached --name-status
```

Message proposé `feat: add isolated document OCR and hybrid catalog research`.

## Inventaire exact des candidats initiaux

<!-- BEGIN_PATHS -->
```text
ai_lab/configs/documents-corpus.lock
ai_lab/configs/documents-demo.compose.yml
ai_lab/configs/documents-demo.env
ai_lab/configs/phase_2a_2/Dockerfile
ai_lab/configs/phase_2a_2/Dockerfile.cuda
ai_lab/configs/phase_2a_2/models.json
ai_lab/configs/phase_2a_2/protocol.json
ai_lab/configs/phase_2a_2/requirements-ppocr-resolved.txt
ai_lab/configs/phase_2a_2/requirements-ppocr.txt
ai_lab/configs/phase_2b/compose.yml
ai_lab/configs/phase_2b/Dockerfile.cpu
ai_lab/configs/phase_2b/models.json
ai_lab/configs/phase_2b/protocol.json
ai_lab/configs/phase_2b/requirements.txt
ai_lab/configs/phase_2c/protocol.json
ai_lab/datasets/synthetic/catalog-adaptation-v1/calibration.jsonl
ai_lab/datasets/synthetic/catalog-adaptation-v1/catalogue.json
ai_lab/datasets/synthetic/catalog-adaptation-v1/manifest.json
ai_lab/datasets/synthetic/catalog-adaptation-v1/test.jsonl
ai_lab/datasets/synthetic/catalog-adaptation-v1/train.jsonl
ai_lab/datasets/synthetic/catalog-adaptation-v1/validation.jsonl
ai_lab/datasets/synthetic/catalog-matching-v1/catalogue.json
ai_lab/datasets/synthetic/catalog-matching-v1/dev-ar-scan.pdf
ai_lab/datasets/synthetic/catalog-matching-v1/dev-fr-native.pdf
ai_lab/datasets/synthetic/catalog-matching-v1/FONT_LICENSE.txt
ai_lab/datasets/synthetic/catalog-matching-v1/manifest.json
ai_lab/datasets/synthetic/catalog-matching-v1/orders.json
ai_lab/datasets/synthetic/catalog-matching-v1/test-ar-native.pdf
ai_lab/datasets/synthetic/catalog-matching-v1/test-ar-scan.pdf
ai_lab/datasets/synthetic/catalog-matching-v1/test-darija-native.pdf
ai_lab/datasets/synthetic/catalog-matching-v1/test-fr-native.pdf
ai_lab/datasets/synthetic/catalog-matching-v1/test-fr-scan.pdf
ai_lab/datasets/synthetic/catalog-matching-v1/test-mixed-scan.pdf
ai_lab/datasets/synthetic/catalog-retrieval-v1/catalogue.json
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/erase-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/erase-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/erase-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/eraseb-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/eraseb-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/folder-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/folder-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/folder-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/foldera-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/foldera-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/glue-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/glue-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/glue-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/gluel-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/gluel-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/markg-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/markg-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/marky-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/marky-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/marky-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n48g-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n48g-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n48g-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n96a-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n96a-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n96a-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n96g-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n96g-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n96g-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n96p-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n96p-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n96p-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n96r-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n96r-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n96r-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/pa4-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/pa4-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/pa4-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/pa5-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/pa5-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/sblack-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/sblack-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/sblack-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/sblue-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/sblue-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/scis-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/scis-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/scis-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/scisl-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/scisl-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/sred-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/sred-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/stap-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/stap-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/stap-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/stapm-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/stapm-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/tape-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/tape-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/tape-2.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/tapeb-0.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/images/tapeb-1.jpg
ai_lab/datasets/synthetic/catalog-retrieval-v1/manifest.json
ai_lab/datasets/synthetic/catalog-retrieval-v1/queries.json
ai_lab/datasets/synthetic/catalog-retrieval-v1/visual.json
ai_lab/datasets/synthetic/documents-v1/examples.jsonl
ai_lab/datasets/synthetic/documents-v1/fictif-dev-ar-scan.pdf
ai_lab/datasets/synthetic/documents-v1/fictif-dev-calibration-ar.pdf
ai_lab/datasets/synthetic/documents-v1/fictif-dev-fr-hybride.pdf
ai_lab/datasets/synthetic/documents-v1/fictif-dev-fr-native.pdf
ai_lab/datasets/synthetic/documents-v1/fictif-dev-fr-photo-penombre.jpg
ai_lab/datasets/synthetic/documents-v1/fictif-dev-fr-scan.pdf
ai_lab/datasets/synthetic/documents-v1/fictif-dev-mix-photo.jpg
ai_lab/datasets/synthetic/documents-v1/fictif-dev-validation-fr.png
ai_lab/datasets/synthetic/documents-v1/fictif-test-ar-bl.pdf
ai_lab/datasets/synthetic/documents-v1/fictif-test-ar-native.pdf
ai_lab/datasets/synthetic/documents-v1/fictif-test-ar-photo.jpg
ai_lab/datasets/synthetic/documents-v1/fictif-test-ar-scan.pdf
ai_lab/datasets/synthetic/documents-v1/fictif-test-fr-bl.png
ai_lab/datasets/synthetic/documents-v1/fictif-test-fr-native.pdf
ai_lab/datasets/synthetic/documents-v1/fictif-test-fr-photo.jpg
ai_lab/datasets/synthetic/documents-v1/fictif-test-fr-scan.pdf
ai_lab/datasets/synthetic/documents-v1/fictif-test-mix-bl.pdf
ai_lab/datasets/synthetic/documents-v1/fictif-test-mix-native.pdf
ai_lab/datasets/synthetic/documents-v1/fictif-test-mix-photo.jpg
ai_lab/datasets/synthetic/documents-v1/fictif-test-mix-scan.pdf
ai_lab/datasets/synthetic/documents-v1/FONT_LICENSE.txt
ai_lab/datasets/synthetic/documents-v1/manifest.json
ai_lab/datasets/synthetic/documents-v2/examples.jsonl
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-01-fr-native.pdf
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-02-fr-scanned.pdf
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-03-fr-photo.jpg
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-04-fr-image.png
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-05-ar-native.pdf
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-06-ar-scanned.pdf
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-07-ar-photo.jpg
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-08-ar-scanned.pdf
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-09-mixed-native.pdf
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-10-mixed-hybrid.pdf
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-11-mixed-photo.jpg
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-12-mixed-scanned.pdf
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-13-fr-native.pdf
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-14-ar-scanned.pdf
ai_lab/datasets/synthetic/documents-v2/fictif-e1b-15-mixed-photo.jpg
ai_lab/datasets/synthetic/documents-v2/FONT_LICENSE.txt
ai_lab/datasets/synthetic/documents-v2/manifest.json
ai_lab/document_experiments/__init__.py
ai_lab/document_experiments/contracts.py
ai_lab/document_experiments/fusion.py
ai_lab/document_experiments/improve.py
ai_lab/document_experiments/llama.py
ai_lab/document_experiments/multimodal.py
ai_lab/document_experiments/ppocr.py
ai_lab/document_experiments/provenance.py
ai_lab/document_experiments/scoring.py
ai_lab/document_experiments/structured.py
ai_lab/README.md
ai_lab/scripts/adaptation_attributes.py
ai_lab/scripts/adaptation_data.py
ai_lab/scripts/analyze_adaptation_baseline.py
ai_lab/scripts/benchmark_catalog_matching.py
ai_lab/scripts/benchmark_documents_v2.py
ai_lab/scripts/benchmark_retrieval.py
ai_lab/scripts/benchmark_retrieval_scale.py
ai_lab/scripts/check_adaptation_resume.py
ai_lab/scripts/evaluate_catalog_adaptation.py
ai_lab/scripts/evaluate_documents.py
ai_lab/scripts/export_adaptation.py
ai_lab/scripts/export_document_campaigns.py
ai_lab/scripts/export_retrieval.py
ai_lab/scripts/extract_matching_fixtures.py
ai_lab/scripts/fetch_document_models.py
ai_lab/scripts/fetch_retrieval_models.py
ai_lab/scripts/generate_adaptation_corpus.py
ai_lab/scripts/generate_document_challenge.py
ai_lab/scripts/generate_documents.py
ai_lab/scripts/generate_matching_corpus.py
ai_lab/scripts/generate_retrieval_corpus.py
ai_lab/scripts/matching_fixtures.py
ai_lab/scripts/probe_retrieval_recipe.py
ai_lab/scripts/retrieval_encoders.py
ai_lab/scripts/review_order_text.py
ai_lab/scripts/run_document_campaign.ps1
ai_lab/scripts/serve_retrieval_encoder.py
ai_lab/scripts/smoke_document_vlm.py
ai_lab/scripts/smoke_ppocr.py
ai_lab/scripts/sync_retrieval_index.py
ai_lab/scripts/train_catalog_encoder.py
ai_lab/scripts/train_catalog_heads.py
ai_lab/tests/test_catalog_adaptation_lab.py
ai_lab/tests/test_catalog_matching_lab.py
ai_lab/tests/test_document_evaluation.py
ai_lab/tests/test_document_phase2a2.py
ai_lab/tests/test_retrieval_lab.py
backend/alembic/env.py
backend/alembic/versions/d2a100000001_document_pipeline.py
backend/alembic/versions/d2a300000001_catalog_aliases.py
backend/alembic/versions/d2b000000001_catalog_embeddings.py
backend/alembic/versions/d2b000000002_alias_group_invalidation.py
backend/app/api/v1/router.py
backend/app/core/config.py
backend/app/modules/auth/permissions.py
backend/app/modules/catalog/alias_models.py
backend/app/modules/catalog/hybrid_rank.py
backend/app/modules/catalog/intelligent_search.py
backend/app/modules/catalog/match_repository.py
backend/app/modules/catalog/match_text.py
backend/app/modules/catalog/matching.py
backend/app/modules/catalog/order_text.py
backend/app/modules/catalog/routes.py
backend/app/modules/catalog/vector_models.py
backend/app/modules/catalog/vector_search.py
backend/app/modules/catalog/vector_sources.py
backend/app/modules/documents/__init__.py
backend/app/modules/documents/catalog_review.py
backend/app/modules/documents/checks.py
backend/app/modules/documents/decode.py
backend/app/modules/documents/engines.py
backend/app/modules/documents/extract.py
backend/app/modules/documents/models.py
backend/app/modules/documents/process.py
backend/app/modules/documents/queue.py
backend/app/modules/documents/routes.py
backend/app/modules/documents/schemas.py
backend/app/modules/documents/service.py
backend/app/modules/documents/storage.py
backend/app/modules/documents/worker.py
backend/app/modules/stocks/service.py
backend/Dockerfile
backend/requirements-dev.lock
backend/requirements.lock
backend/requirements.txt
backend/tests/test_catalog_matching.py
backend/tests/test_catalog_vectors.py
backend/tests/test_documents.py
docker-compose.yml
docs/AI_ARCHITECTURE.md
docs/AI_EXPERIMENTATION_PLAN.md
docs/AI_TECHNOLOGY_DECISIONS.md
docs/phase_2a_1_captures/01-liste-documents.png
docs/phase_2a_1_captures/02-revue-pdf-natif.png
docs/phase_2a_1_captures/03-ocr-pdf-scanne.png
docs/phase_2a_1_captures/04-revue-photo-mobile.png
docs/phase_2a_1_captures/05-validation-mobile.png
docs/PHASE_2A_1_REPORT.md
docs/phase_2a_1_results/restart-verification.json
docs/phase_2a_1_results/test.csv
docs/phase_2a_1_results/test.json
docs/phase_2a_1_results/train.csv
docs/phase_2a_1_results/train.json
docs/PHASE_2A_2_REPORT.md
docs/phase_2a_2_results/comparaison.csv
docs/phase_2a_2_results/comparaison.json
docs/phase_2a_2_results/documents.csv
docs/phase_2a_3_captures/2a3-ambiguite-catalogue.png
docs/phase_2a_3_captures/2a3-proposition-catalogue.png
docs/PHASE_2A_3_REPORT.md
docs/phase_2a_3_results/lines.csv
docs/phase_2a_3_results/matching.csv
docs/phase_2a_3_results/matching.json
docs/phase_2b_captures/2b-catalogue-multilingue.png
docs/phase_2b_captures/2b-revue-documentaire.png
docs/PHASE_2B_REPORT.md
docs/phase_2b_results/comparaison.csv
docs/phase_2b_results/comparaison.json
docs/phase_2b_results/passage_echelle.csv
docs/phase_2b_results/recette.json
docs/PHASE_2C_MODEL_CARD.md
docs/PHASE_2C_REPORT.md
docs/phase_2c_results/comparaison.csv
docs/phase_2c_results/comparaison.json
docs/phase_2c_results/diagnostic-phase2b.json
docs/phase_2c_results/entrainement.json
docs/phase_2c_results/loss-validation.png
docs/phase_2c_results/loss.csv
docs/phase_2c_results/observations.json
docs/phase_2c_results/validation.csv
docs/PROJECT_ROADMAP.md
frontend/e2e/documents.playwright.mjs
frontend/e2e/retrieval.playwright.mjs
frontend/playwright.config.mjs
frontend/src/App.tsx
frontend/src/catalog.css
frontend/src/documents.css
frontend/src/features/catalog/intelligent.test.tsx
frontend/src/features/catalog/IntelligentProducts.tsx
frontend/src/features/documents/CatalogMatch.tsx
frontend/src/features/documents/DocumentReview.tsx
frontend/src/features/documents/documents.test.tsx
frontend/src/features/navigation.ts
frontend/src/pages/Documents.tsx
frontend/src/pages/Products.tsx
frontend/src/types/documents.ts
README.md
scripts/prepare_document_demo.py
scripts/verify_document_restart.py
```
<!-- END_PATHS -->
