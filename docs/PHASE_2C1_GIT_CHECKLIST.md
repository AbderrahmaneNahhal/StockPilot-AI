# Phase 2C.1 — Dossier Git après clôture de sécurité

Révision du 10 décembre 2026. Branche `main`, HEAD
`b92e6bbfa9a6bfa8186f014b11accf0095544800`. Le périmètre ci-dessous est
autorisé pour l’ajout sélectif après les contrôles de contenu. Le propriétaire
a confirmé les sept vérifications métier sur la pile principale. Le commit
et le push relèvent de sa validation finale.
Le [rapport 2C.1](PHASE_2C1_REPORT.md) conserve le verdict de la campagne du
9 décembre. Le [rapport de rotation](SECRET_ROTATION_REPORT.md) détaille la
vérification du nouvel accès PostgreSQL.

## Contenu et différences avec les lots précédents

Les 326 chemins de la checklist après rotation restent inclus. Le lot ajoute
`backend/app/cli.py`, `backend/tests/test_cli.py` et `.gitattributes`.
La CLI qualifiée en recette explique un refus de validation et limite le
diagnostic PostgreSQL au `SQLSTATE`. Cinq tests ciblés ont réussi. La pile
principale conserve l’image de la rotation, et le propriétaire a récupéré
l’accès ADMIN par la commande déjà déployée.

La règle `.gitattributes` préserve les 41 contenus que Git aurait normalisés,
dont 16 PDF identifiés comme binaires pour le diff Git. Pour les 25 fichiers
texte concernés, Git reconnaît les fins
de ligne CRLF sans désactiver les autres contrôles d’espaces. La règle
autorise les espaces finaux uniquement pour trois licences de police d’origine. Les 164 fichiers gelés gardent leurs octets et
empreintes. Cinq chemins déjà suivis avaient rejoint les 320 initialement
approuvés, puis `docs/SECRET_ROTATION_REPORT.md` avait porté le lot à 326.

| Chemin supplémentaire | Changement dans le workspace |
| --- | --- |
| `.env.example` | Champs PostgreSQL obligatoires et exemple de format d’URL avec marqueurs fictifs. |
| `docs/ARCHITECTURE.md` | Documentation du stockage privé local et du Compose actuel. |
| `docs/DEVELOPMENT.md` | Contrat de configuration privée et modes natif et Compose. |
| `infra/minio/Dockerfile` | Suppression de la définition de build de l’ancien service optionnel. |
| `scripts/audit_git_secrets.py` | Retrait de l’exception concernant les anciennes valeurs. Contrôle étendu aux mots de passe contenus dans les URI. |

Le Compose, le modèle de configuration FastAPI, le README, les décisions
techniques IA et cette checklist figurent déjà parmi les 320 chemins.
L’API et le worker du Compose principal construisent leur URL PostgreSQL
via SQLAlchemy à partir des champs privés obligatoires. Le mode natif lit
`DATABASE_URL`. La recette 2C.1 utilise des URL privées distinctes pour l’API,
le worker et l’indexeur. Le `.env` principal a été actualisé par la rotation.
L’empreinte de la clé JWT concorde avant et après. Le contrôle de dépendances
confirme le stockage privé local. Le service MinIO et sa déclaration de
volume ont été retirés du Compose. Les éventuels volumes hérités sont conservés.

## Contrôle de sécurité et exposition historique

Les anciennes valeurs par défaut de PostgreSQL et MinIO correspondaient aux
mots de passe du fichier privé de la pile principale. Elles figuraient dans
`.env.example`, `docker-compose.yml` et, pour PostgreSQL, dans
`backend/app/core/config.py`. `scripts/audit_git_secrets.py` contenait une
exception fondée sur ces valeurs. Les identifiants de
`ai_lab/configs/documents-demo.env` appartiennent à la recette fictive et
diffèrent de ceux de la configuration principale.

Les cinq commits accessibles depuis la référence locale `origin/main`
contiennent les deux catégories de mots de passe. La référence locale et
`HEAD` pointent vers le même commit. La visibilité actuelle du dépôt distant
est hors de cette vérification.

| Commit | Mots de passe historiques | Exception dans le script d’audit |
| --- | --- | --- |
| `007b93521d25aafc8c8688988908529efbde43c5` | PostgreSQL, MinIO | Absente |
| `92797f9968b082cfb8e5ed51286bede4b2372581` | PostgreSQL, MinIO | Absente |
| `47d38170272ae5340164c98720beb065dcda5dd6` | PostgreSQL, MinIO | Présente |
| `acdb52cf3dc66c24d77f2b6aa6264253bcebc45b` | PostgreSQL, MinIO | Présente |
| `b92e6bbfa9a6bfa8186f014b11accf0095544800` | PostgreSQL, MinIO | Présente |

Le scan de la copie de travail ne retrouve aucun mot de passe de la
configuration privée, même sous sa forme encodée, ni motif de clé privée ou
de jeton. La clé JWT privée ne correspond à aucun blob historique examiné.
Les personnes qui disposent de l’historique ou d’une copie peuvent accéder
aux anciennes valeurs PostgreSQL et MinIO. Le mot de passe PostgreSQL a été
révoqué sur le cluster pgvector principal, avec refus constaté après
redémarrage. Les trois conteneurs Alpine qui utilisaient l’ancienne
configuration ont été retirés après authentification et relecture de leur
archive chiffrée. Leurs volumes et réseaux sont conservés. Le worker de
démonstration, dont la base fictive était arrêtée, a également été arrêté
après vérification de l’absence de décodage et d’OCR en cours. Aucun service
MinIO StockPilot ni réutilisation du mot de passe MinIO n’a été trouvé dans
les services locaux contrôlés.

### Rotation proposée pour approbation distincte

1. Inventorier les services et outils qui utilisent le rôle PostgreSQL
   concerné. Prévoir une fenêtre, un accès d’administration indépendant,
   une sauvegarde vérifiée et une procédure de reprise.
2. Pendant la fenêtre approuvée, générer un mot de passe neuf dédié à la pile
   et le changer dans PostgreSQL par saisie masquée. Mettre à jour le fichier
   privé, l’URI native avec le mot de passe encodé et les autres clients qui
   utilisent ce rôle. Changer uniquement le fichier privé rendrait les
   connexions incohérentes avec la base existante.
3. Recharger les clients autorisés, puis vérifier les nouvelles connexions,
   le login applicatif, le catalogue et les stocks. Les connexions ouvertes
   avec l’ancien mot de passe peuvent subsister jusqu’à leur fermeture.
   Les nouvelles connexions qui le présentent échoueront. En cas d’échec,
   reprendre par l’accès d’administration indépendant.
4. Inventorier tout service MinIO hérité. Révoquer ou remplacer l’identité
   exposée si elle est encore active ou réutilisée ailleurs, puis mettre à
   jour les consommateurs concernés. Conserver les volumes pendant l’inventaire.

La rotation ci-dessus a été exécutée sur pgvector après qualification et
restauration isolée. Toute intervention sur Alpine ou décision concernant
l’historique relève d’une autorisation distincte.

## Validation et exclusions

- **28 contrôles ciblés** de résolution Compose, FastAPI et SQLAlchemy ont
  réussi. Ils couvrent les profils principal et isolés, les caractères
  réservés et le refus des champs manquants. **6 tests backend** de santé et
  de masquage ont réussi avec une URI fictive. Aucun conteneur ni PostgreSQL
  n’a été démarré.
- Les 164 empreintes SHA‑256 gelées concordent. Les 115 binaires candidats
  restent les 31 PDF, 71 JPEG et 13 PNG de l’inventaire synthétique contrôlé.
- Le scan de fin de rotation ne trouve ni l’ancien ni le nouveau mot de
  passe PostgreSQL dans les fichiers versionnables. Les configurations
  privées de sauvegarde et les clés de chiffrement restent ignorées.
- `.env`, `.secrets/jwt.key`, les paramètres privés de `.cache/`, les
  sauvegardes, poids et archives dont `AUDIT_PHASE_2C1.zip` restent ignorés.
  Le modèle `.env.example`, le fichier de recette fictif et les fixtures
  synthétiques restent compris dans le lot.

## Ajout sélectif proposé

La liste autorisée comprend le chemin de la définition MinIO retirée afin
d’indexer sa suppression avec le reste du lot. L’index doit correspondre à
cette liste et passer le contrôle Git standard et la vérification de contenu.
Les limites de performance IA, l’autorisation des données réelles et la
Phase 2D relèvent de décisions distinctes. [État de qualification](PHASE_2C1_VALIDATION_MATRIX.json)

```powershell
$Phase2c1Plan = Get-Content -Raw -Encoding UTF8 docs/PHASE_2C1_GIT_CHECKLIST.md
$Phase2c1List = [regex]::Match($Phase2c1Plan, '(?s)<!-- chemins-debut -->\s*```text\s*(.*?)\s*```\s*<!-- chemins-fin -->').Groups[1].Value
$Phase2c1Paths = @($Phase2c1List -split '\r?\n' | Where-Object { $_ })
$Phase2c1Manifest = Join-Path (Resolve-Path .cache) 'phase2c1-publication-paths.txt'
[IO.File]::WriteAllLines($Phase2c1Manifest, [string[]]$Phase2c1Paths, [Text.UTF8Encoding]::new($false))
git --literal-pathspecs add --pathspec-from-file="$Phase2c1Manifest"
git diff --cached --name-status
git diff --cached --stat
git diff --cached --check
```

Message de commit proposé

```text
feat: implement and stabilize multilingual AI document processing and retrieval
```

## Liste exacte

**329 chemins** dans le delta, dont **328 fichiers présents** et **1 suppression
de fichier de définition**. Taille de la copie de travail **28 516 603 octets**,
checklist comprise. La suppression compte pour zéro octet.

<!-- chemins-debut -->
```text
.env.example
.gitattributes
.gitignore
README.md
ai_lab/README.md
ai_lab/configs/documents-corpus.lock
ai_lab/configs/documents-demo.compose.yml
ai_lab/configs/documents-demo.env
ai_lab/configs/phase_2a_2/Dockerfile
ai_lab/configs/phase_2a_2/Dockerfile.cuda
ai_lab/configs/phase_2a_2/models.json
ai_lab/configs/phase_2a_2/protocol.json
ai_lab/configs/phase_2a_2/requirements-ppocr-resolved.txt
ai_lab/configs/phase_2a_2/requirements-ppocr.txt
ai_lab/configs/phase_2b/Dockerfile.cpu
ai_lab/configs/phase_2b/compose.yml
ai_lab/configs/phase_2b/models.json
ai_lab/configs/phase_2b/protocol.json
ai_lab/configs/phase_2b/requirements.txt
ai_lab/configs/phase_2c/protocol.json
ai_lab/configs/phase_2c1/compose.yml
ai_lab/datasets/synthetic/catalog-adaptation-v1/calibration.jsonl
ai_lab/datasets/synthetic/catalog-adaptation-v1/catalogue.json
ai_lab/datasets/synthetic/catalog-adaptation-v1/manifest.json
ai_lab/datasets/synthetic/catalog-adaptation-v1/test.jsonl
ai_lab/datasets/synthetic/catalog-adaptation-v1/train.jsonl
ai_lab/datasets/synthetic/catalog-adaptation-v1/validation.jsonl
ai_lab/datasets/synthetic/catalog-matching-v1/FONT_LICENSE.txt
ai_lab/datasets/synthetic/catalog-matching-v1/catalogue.json
ai_lab/datasets/synthetic/catalog-matching-v1/dev-ar-scan.pdf
ai_lab/datasets/synthetic/catalog-matching-v1/dev-fr-native.pdf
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
ai_lab/datasets/synthetic/documents-v1/FONT_LICENSE.txt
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
ai_lab/datasets/synthetic/documents-v1/manifest.json
ai_lab/datasets/synthetic/documents-v2/FONT_LICENSE.txt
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
ai_lab/scripts/adaptation_attributes.py
ai_lab/scripts/adaptation_data.py
ai_lab/scripts/analyze_adaptation_baseline.py
ai_lab/scripts/benchmark_catalog_matching.py
ai_lab/scripts/benchmark_documents_v2.py
ai_lab/scripts/benchmark_retrieval.py
ai_lab/scripts/benchmark_retrieval_scale.py
ai_lab/scripts/calibration_integrity.py
ai_lab/scripts/check_adaptation_resume.py
ai_lab/scripts/checkpoint_trust.py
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
ai_lab/tests/test_phase2c1_integrity.py
ai_lab/tests/test_retrieval_lab.py
backend/Dockerfile
backend/alembic/env.py
backend/alembic/versions/d2a100000001_document_pipeline.py
backend/alembic/versions/d2a300000001_catalog_aliases.py
backend/alembic/versions/d2b000000001_catalog_embeddings.py
backend/alembic/versions/d2b000000002_alias_group_invalidation.py
backend/alembic/versions/d2c100000001_worker_health.py
backend/app/api/v1/health.py
backend/app/cli.py
backend/app/core/config.py
backend/app/db/schema.py
backend/app/db/session.py
backend/app/main.py
backend/app/modules/auth/permissions.py
backend/app/modules/catalog/alias_models.py
backend/app/modules/catalog/hybrid_rank.py
backend/app/modules/catalog/images.py
backend/app/modules/catalog/intelligent_search.py
backend/app/modules/catalog/match_repository.py
backend/app/modules/catalog/match_text.py
backend/app/modules/catalog/matching.py
backend/app/modules/catalog/media_decode.py
backend/app/modules/catalog/order_text.py
backend/app/modules/catalog/reindex.py
backend/app/modules/catalog/routes.py
backend/app/modules/catalog/vector_models.py
backend/app/modules/catalog/vector_search.py
backend/app/modules/catalog/vector_sources.py
backend/app/modules/documents/__init__.py
backend/app/modules/documents/availability.py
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
backend/requirements-dev.lock
backend/requirements.lock
backend/requirements.txt
backend/tests/conftest.py
backend/tests/test_catalog_matching.py
backend/tests/test_catalog_vectors.py
backend/tests/test_cli.py
backend/tests/test_documents.py
backend/tests/test_phase2c1.py
docker-compose.yml
docs/AI_ARCHITECTURE.md
docs/AI_EXPERIMENTATION_PLAN.md
docs/AI_TECHNOLOGY_DECISIONS.md
docs/ARCHITECTURE.md
docs/AUDIT_PRE_PHASE_2D.md
docs/AUDIT_PRE_PHASE_2D_FINDINGS.json
docs/AUDIT_PRE_PHASE_2D_GIT_CHECKLIST.md
docs/DEVELOPMENT.md
docs/PHASE_2A_1_REPORT.md
docs/PHASE_2A_2_REPORT.md
docs/PHASE_2A_3_REPORT.md
docs/PHASE_2B_REPORT.md
docs/PHASE_2C1_GIT_CHECKLIST.md
docs/PHASE_2C1_REMEDIATION_PLAN.md
docs/PHASE_2C1_REPORT.md
docs/PHASE_2C1_VALIDATION_MATRIX.json
docs/PHASE_2C_MODEL_CARD.md
docs/PHASE_2C_REPORT.md
docs/PROJECT_ROADMAP.md
docs/ROADMAP.md
docs/SECRET_ROTATION_REPORT.md
docs/phase_2a_1_captures/01-liste-documents.png
docs/phase_2a_1_captures/02-revue-pdf-natif.png
docs/phase_2a_1_captures/03-ocr-pdf-scanne.png
docs/phase_2a_1_captures/04-revue-photo-mobile.png
docs/phase_2a_1_captures/05-validation-mobile.png
docs/phase_2a_1_results/restart-verification.json
docs/phase_2a_1_results/test.csv
docs/phase_2a_1_results/test.json
docs/phase_2a_1_results/train.csv
docs/phase_2a_1_results/train.json
docs/phase_2a_2_results/comparaison.csv
docs/phase_2a_2_results/comparaison.json
docs/phase_2a_2_results/documents.csv
docs/phase_2a_3_captures/2a3-ambiguite-catalogue.png
docs/phase_2a_3_captures/2a3-proposition-catalogue.png
docs/phase_2a_3_results/lines.csv
docs/phase_2a_3_results/matching.csv
docs/phase_2a_3_results/matching.json
docs/phase_2b_captures/2b-catalogue-multilingue.png
docs/phase_2b_captures/2b-revue-documentaire.png
docs/phase_2b_results/comparaison.csv
docs/phase_2b_results/comparaison.json
docs/phase_2b_results/passage_echelle.csv
docs/phase_2b_results/recette.json
docs/phase_2c_results/comparaison.csv
docs/phase_2c_results/comparaison.json
docs/phase_2c_results/diagnostic-phase2b.json
docs/phase_2c_results/entrainement.json
docs/phase_2c_results/loss-validation.png
docs/phase_2c_results/loss.csv
docs/phase_2c_results/observations.json
docs/phase_2c_results/validation.csv
frontend/e2e/documents.playwright.mjs
frontend/e2e/retrieval.playwright.mjs
frontend/playwright.config.mjs
frontend/src/App.tsx
frontend/src/catalog.css
frontend/src/documents.css
frontend/src/features/catalog/IntelligentProducts.tsx
frontend/src/features/catalog/intelligent.test.tsx
frontend/src/features/documents/CatalogMatch.tsx
frontend/src/features/documents/DocumentReview.tsx
frontend/src/features/documents/documents.test.tsx
frontend/src/features/navigation.ts
frontend/src/hooks/useSystemStatus.ts
frontend/src/layouts/AppLayout.tsx
frontend/src/pages/Documents.tsx
frontend/src/pages/Products.tsx
frontend/src/services/api.ts
frontend/src/types/documents.ts
infra/minio/Dockerfile
scripts/audit_git_secrets.py
scripts/phase2c1_acceptance.py
scripts/phase2c1_backup.py
scripts/phase2c1_recipe.py
scripts/prepare_document_demo.py
scripts/run_e2e.py
scripts/verify_document_restart.py
```
<!-- chemins-fin -->
