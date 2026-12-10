# Phase 2A.3 · Rapprochement commercial multilingue

**8 décembre 2026 · StockPilot AI · Recette isolée**

La revue documentaire peut rapprocher une ligne du catalogue, expliquer les
candidats et enregistrer une confirmation humaine avec un alias facultatif.
Sur le test synthétique, le bon produit est en tête sur 21 lignes sur 21 à
partir des annotations et sur 19 lignes sur 21 après extraction. Le triplet
produit, quantité et conditionnement est correct sur 11 lignes sur 21 après
extraction. La recette utilise le catalogue PostgreSQL et le pipeline
documentaire de la phase 2A.1. L’extracteur déterministe amélioré de la phase
2A.2 sert à mesurer les erreurs en laboratoire.
[Rapport 2A.1](PHASE_2A_1_REPORT.md) · [Rapport 2A.2](PHASE_2A_2_REPORT.md)

## Architecture et données

```mermaid
flowchart LR
    PDF[Document en revue] --> Input[Ligne et fournisseur à identifier]
    Text[Message collé localement] --> Draft[Brouillon quantité et conditionnement]
    Draft --> Input
    Input --> Search[Recherche de candidats PostgreSQL]
    Search --> Rank[Classement et contrôles commerciaux]
    Rank --> Review[Proposition et alternatives]
    Review --> Human[Confirmation humaine]
    Human --> Audit[Révision documentaire et audit]
    Human --> Alias[Alias validé facultatif]
```

- `GET /api/v1/documents/{id}/lines/{index}/catalog` est une lecture sur la
  version enregistrée de la ligne. `q` permet une sélection manuelle dans le
  catalogue actif. Le `PUT` correspondant verrouille le document et exige la
  version affichée. ADMIN et STOCK_MANAGER emploient le périmètre documentaire
  existant. L’alias exige également `catalog.write`.
- Le texte extrait et ses preuves restent dans `extraction`. Les champs revus
  restent dans `review`. Les confirmations, l’UUID du produit, les candidats
  visibles lors de la décision, les alertes et leur provenance sont conservés
  dans `checks.catalog_confirmations`. Les événements d’audit conservent
  l’acteur, la révision et les valeurs avant et après. Une correction du
  fournisseur, de la désignation, de la référence ou du conditionnement
  invalide le rapprochement concerné. Une correction de quantité peut le
  conserver. La clôture documentaire garde son propre bouton et sa révision.
- `product_aliases` contient la forme d’origine, la forme normalisée, la langue,
  l’UUID produit, le fournisseur facultatif, le statut, la provenance
  documentaire et le validateur. La date et l’audit tracent la création.
  L’unicité concerne la même forme validée pour le même produit, la même
  langue et le même contexte. Une désignation peut donc désigner plusieurs
  produits. Une seconde validation réutilise l’identifiant de l’alias.
- La confirmation conserve la preuve OCR et le produit interne sélectionné.
  Les produits, codes-barres, prix, fournisseurs et stocks servent de données
  de référence. Le service écrit uniquement la revue, son audit et l’alias
  explicitement validé. La migration `d2a300000001` a été appliquée aux bases de
  test isolées. L’entrée de revue est activée en recette par
  `DOCUMENT_MATCHING_ENABLED=true`.

[Routes](../backend/app/modules/documents/routes.py) · [Service de revue](../backend/app/modules/documents/catalog_review.py) · [Migration](../backend/alembic/versions/d2a300000001_catalog_aliases.py)

## Normalisation et classement

La normalisation replie la casse, les accents, les marques diacritiques arabes,
les variantes d’alef et de ya, les chiffres Unicode et les variantes d’espaces
et de ponctuation. Un lexique limité rapproche notamment `دفتر`, `daftar` et
`cahier`, ainsi que `moraba3at` et `quadrillé`. Les références utilisent une
clé distincte qui préserve les séparateurs significatifs. Les nombres de
pages, formats A4 et A5, tailles de carreaux, couleurs, marques repérées dans
le catalogue et dimensions en millimètres restent des attributs contrôlables.
Les unités sont comparées aux conditionnements actifs du produit. Un
code-barres ou une référence fournisseur peut fixer un conditionnement précis.

La recherche utilise SKU, code-barres, référence fournisseur, alias validé,
désignation normalisée, désignation fournisseur et recherche approximative.
La requête `pg_trgm` utilise l’opérateur `%` sur `products.name_key` et classe
selon la similarité. Un complément de termes commerciaux issus du lexique
retrouve des candidats quand le recouvrement par trigrammes est faible.
L’index GIN existant reste utilisable pour les requêtes compatibles. Le
catalogue synthétique est trop petit pour mesurer le passage à l’échelle.
[Documentation PostgreSQL 17](https://www.postgresql.org/docs/17/pgtrgm.html)

Un candidat porte ses sources, attributs compatibles, attributs à vérifier,
contradictions et conditionnement lorsqu’il est unique. Les états sont
`EXACT`, `PROPOSED`, `AMBIGUOUS`, `UNKNOWN` et `CONTRADICTORY`. Une référence
connue dont les attributs contredisent la pièce déclenche une alerte. Une
référence inconnue bloque une proposition déduite des autres indices lorsque
ceux-ci renvoient des candidats. Les nombres de classement sont des scores
internes. Un choix reste humain, y compris face à un identifiant exact.

Le contrat `CandidateSource` fournit les candidats et les marques reconnues.
La vérification est indépendante de PostgreSQL. La phase 2B pourra comparer
une nouvelle source et un reranking sous ce contrat, en conservant les
contrôles métier et une baseline lexicale reproductible.
[Normalisation](../backend/app/modules/catalog/match_text.py) · [Recherche PostgreSQL](../backend/app/modules/catalog/match_repository.py) · [Contrat et classement](../backend/app/modules/catalog/matching.py)

## Corpus et protocole

Le corpus `catalog-matching-v1` contient 12 produits fictifs proches, deux
fournisseurs, six alias fictifs préexistants et huit PDF. Le développement
compte 2 pièces et 8 lignes. Le test compte 6 pièces et 40 lignes en français,
arabe, Darija latine et mélange de scripts. Les UUID sont définis dans le
catalogue de référence avant le calcul des candidats. Le test comprend 21
produits identifiables, 6 inconnus, 6 ambiguïtés et 7 contradictions. Les deux
sens de « Atlas réglure fine » proviennent du catalogue de référence fictif.
Les désignations normalisées de développement et de test sont disjointes.
Les alias préexistants ont été définis séparément comme entrées du catalogue.
Les corpus et résultats précédents sont conservés.

Le SHA-256 du manifeste est
`841123188e407437b29389a952035d3c21d1b3068e61a049bb1890f6e8571cc8`.
Deux générations ont produit la même empreinte. La lecture sur annotations
isole le moteur de rapprochement. La lecture sur données extraites utilise
PDFium et Tesseract CPU avec les règles du déterministe de la phase 2A.2.
Pour cette lecture, les coordonnées verticales des lignes imprimées fixent
l’appariement d’évaluation même en l’absence de référence. Une ligne sans
résultat OCR reste dans le dénominateur. Le fournisseur de la campagne OCR
vient aussi de la pièce extraite. L’inférence OCR se déroule sans réseau et
sans accès à PostgreSQL.

Top-1, Recall@3, Recall@5 et MRR concernent les lignes dont le produit est
identifiable. Le classement peut placer un bon candidat en tête tout en
signalant une ambiguïté. Le triplet exige une proposition du bon produit, la
quantité exacte et un conditionnement compatible unique. Le taux de
rapprochements incorrects a pour dénominateur les propositions émises. La
latence mesure une recherche de ligne depuis le client Python local jusqu’au
classement, avec PostgreSQL 17 et `pg_trgm`. Elle exclut le rendu, l’OCR, le
navigateur et le temps humain. Le p95 utilise le rang supérieur.
[Manifeste](../ai_lab/datasets/synthetic/catalog-matching-v1/manifest.json) · [Catalogue](../ai_lab/datasets/synthetic/catalog-matching-v1/catalogue.json)

## Résultats expérimentaux

| Entrée et configuration | Top-1 | Recall@3 | Recall@5 | MRR | Triplet exact | Ambiguïtés signalées |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Annotations · identifiants | 19,05 % | 19,05 % | 19,05 % | 0,1905 | 19,05 % | 0/6 |
| Annotations · + désignations | 28,57 % | 28,57 % | 28,57 % | 0,2857 | 28,57 % | 0/6 |
| Annotations · + alias | 47,62 % | 47,62 % | 47,62 % | 0,4762 | 47,62 % | 1/6 |
| Annotations · + trigrammes | 100,00 % | 100,00 % | 100,00 % | 1,0000 | 100,00 % | 3/6 |
| Annotations · + termes commerciaux | 100,00 % | 100,00 % | 100,00 % | 1,0000 | 95,24 % | 6/6 |
| Extraction réelle · système complet | 90,48 % | 90,48 % | 90,48 % | 0,9048 | 52,38 % | 5/6 |

Le système complet a proposé 20 produits corrects sur les annotations et
17 sur l’extraction, avec zéro proposition de mauvais produit dans ces deux
séries. Il a détecté les 6 inconnus et les 7 contradictions dans les deux
séries. L’ajout des termes commerciaux porte le rappel des ambiguïtés de 3/6
à 6/6 sur annotations. Il signale aussi une ambiguïté supplémentaire sur
« Stylo Obsidienne », dont l’alias correct reste en tête. Le gain de couverture
des ambiguïtés s’accompagne donc d’une confirmation supplémentaire.

| Langue | Lignes / identifiables | Top-1 OCR | Triplet OCR | Ambiguïtés OCR | Médiane / p95 du rapprochement OCR |
| --- | ---: | ---: | ---: | ---: | ---: |
| Français | 15 / 9 | 100,00 % | 55,56 % | 2/2 | 23,11 / 32,46 ms |
| Arabe | 13 / 7 | 71,43 % | 42,86 % | 1/2 | 20,78 / 31,42 ms |
| Darija latine | 6 / 3 | 100,00 % | 100,00 % | 1/1 | 24,61 / 27,39 ms |
| Mixte | 6 / 2 | 100,00 % | 0,00 % | 1/1 | 22,07 / 26,07 ms |
| Total | 40 / 21 | 90,48 % | 52,38 % | 5/6 | 22,21 / 31,42 ms |

Le p95 de recherche sur annotations est de 31,73 ms, avec une médiane de
21,69 ms. Les 40 positions attendues contiennent 37 lignes extraites. Les
trois absences proviennent du scan arabe. La comparaison des champs relève
17 quantités manquantes ou différentes, 12 désignations normalisées
différentes, 4 unités différentes et 2 références différentes, en incluant
les lignes manquantes. Ainsi, les deux produits identifiables du document
mixte arrivent en tête, avec une quantité insuffisante pour valider le
triplet. Le moteur a notamment échoué sur la formulation d’un conditionnement
de rame en arabe après OCR. Les strates ne contiennent que quelques exemples
et les scores décrivent cette recette synthétique.
[Agrégats CSV](phase_2a_3_results/matching.csv) · [Lignes CSV](phase_2a_3_results/lines.csv) · [Détail JSON](phase_2a_3_results/matching.json)

## Revue documentaire

L’écran affiche l’original et la désignation normalisée, les alternatives
et leur SKU, les indices et contradictions, l’état de la proposition et la
recherche manuelle. Le bouton de confirmation est désactivé si l’utilisateur
n’a pas choisi de produit. Les corrections non enregistrées doivent être
enregistrées avant une confirmation. La preuve reste consultable après
rechargement.
[Proposition et attributs](phase_2a_3_captures/2a3-proposition-catalogue.png) · [Ambiguïté et preuve](phase_2a_3_captures/2a3-ambiguite-catalogue.png)

## Brouillon issu d’un message copié

Le script local accepte du texte saisi ou copié et sépare les quantités et
unités explicites des désignations. Il réutilise la même recherche sur une
transaction en lecture seule. Cinq messages synthétiques donnent les 11
lignes attendues. Les 5 lignes dont le produit est identifiable satisfont
le triplet attendu, les 4 ambiguïtés sont signalées, le produit absent reste
inconnu et l’unité contradictoire déclenche une alerte. Le résultat est un
brouillon sans opération commerciale ni connexion à WhatsApp. Les messages
télégraphiques à plusieurs lectures, les remplacements et les références
implicites nécessitent encore une clarification.
[Messages synthétiques](../ai_lab/datasets/synthetic/catalog-matching-v1/orders.json) · [Script local](../ai_lab/scripts/review_order_text.py)

## Non-régression et intégrité

| Suite | Résultat |
| --- | --- |
| Backend PostgreSQL | 157 tests réussis, dont 3 tests de rapprochement et d’autorisation |
| Frontend | 59 tests réussis, vérification TypeScript et build réussis |
| Laboratoire | 35 tests réussis |
| Chromium métier | 27 scénarios réussis |
| Chromium documentaire | 5 scénarios réussis, dont le rapprochement, l’alias et la conservation de la preuve |

Les tests contrôlent les refus d’accès, les confirmations sous révision,
l’isolation des alias fournisseur, l’ambiguïté, l’idempotence d’un alias et
la conservation de l’extraction. Les comptages produits, conditionnements et
mouvements sont identiques avant et après confirmation dans le test dédié.
La migration et les tests utilisent les bases fictives. La pile principale
conserve sa révision de base.

## Essai terrain à préparer

1. Obtenir l’accord explicite du propriétaire sur les pièces autorisées, les
   opérateurs, le périmètre de partage, la conservation et l’emplacement de
   stockage. Attribuer des identifiants opaques aux pièces. Utiliser un dossier
   local privé hors Git et une base de recette distincte.
2. Relever la source et le SHA-256 local. Importer les pièces via la revue
   documentaire. Associer à chaque ligne annotée le document, le numéro de
   page, le fournisseur de référence, la désignation originale, l’UUID
   produit si connu, la quantité, le conditionnement, l’état attendu et
   l’emplacement de preuve. Faire arbitrer les cas ambigus par une seconde
   personne. Geler les annotations et la version du catalogue.
3. Réserver des familles et fournisseurs à l’évaluation. Présenter en ordre
   alterné des lots équivalents aux opérateurs. Comparer la saisie manuelle,
   la correction de l’OCR et la correction assistée par rapprochement.
   Mesurer le temps actif jusqu’à la validation, les corrections par champ,
   les clarifications et les erreurs restantes face à la vérité arbitrée.
   Ventiler les résultats par opérateur, langue et format, avec les absences.

Aucun corpus métier autorisé ni opérateur n’a été utilisé pendant la phase.
Les gains de temps, les erreurs résiduelles humaines et les performances sur
le catalogue commercial restent à mesurer.

## Reproduction locale

PowerShell depuis la racine, avec le profil de recette documentaire 2A.1 et
la migration `d2a300000001` sur la base isolée `stockpilot_e2e_documents_demo_test`.
La base sœur `stockpilot_documents_regression_test` reçoit les tests et le
benchmark. Le script backend vérifie le suffixe `_test`. Le chargeur du corpus
vérifie les deux noms autorisés au niveau de la connexion PostgreSQL.

```powershell
$Py = '.\backend\.venv\Scripts\python.exe'
$env:DOCUMENT_MATCHING_ENABLED = 'true'
$Demo = @('--project-name','stockpilot-documents-demo','--env-file','ai_lab/configs/documents-demo.env',
  '-f','docker-compose.yml','-f','ai_lab/configs/documents-demo.compose.yml','--profile','documents')
& $Py scripts/prepare_document_demo.py
docker compose @Demo up -d --wait postgres
docker compose @Demo build backend frontend document-worker
docker compose @Demo run --rm --no-deps backend python -c "import subprocess; from sqlalchemy import create_engine,text; from app.core.config import get_settings; e=create_engine(get_settings().database_url.get_secret_value(),hide_parameters=True); c=e.connect(); assert c.scalar(text('select current_database()'))=='stockpilot_e2e_documents_demo_test'; c.close(); subprocess.run(['alembic','upgrade','head'],check=True)"
docker compose @Demo up -d backend frontend document-worker
& $Py ai_lab/scripts/matching_fixtures.py --database stockpilot_e2e_documents_demo_test
& $Py scripts/prepare_document_demo.py --test-run --catalog-matching --capture-dir .cache/phase2a3/chromium-captures
```

Si la base sœur de test n’existe pas encore, la créer dans le seul PostgreSQL
de recette. Puis lancer la suite backend isolée pour y appliquer le schéma.

```powershell
$Database = 'stockpilot_documents_regression_test'
$Exists = docker compose @Demo exec -T postgres psql -U documents_demo -d stockpilot_e2e_documents_demo_test -Atc "SELECT 1 FROM pg_database WHERE datname = '$Database'"
if ($LASTEXITCODE) { throw 'Connexion à la recette impossible.' }
if ($Exists -ne '1') { docker compose @Demo exec -T postgres createdb -U documents_demo $Database }
$env:TEST_DATABASE_URL = "postgresql+psycopg://documents_demo:documents_local_fixture_only@127.0.0.1:55481/$Database"
& $Py scripts/run_backend_tests.py -q tests/test_catalog_matching.py
```

La génération des PDF utilise les dépendances du corpus précédent et le TTF
DejaVu Sans 2.37 avec l’empreinte du manifeste.

```powershell
& $Py ai_lab/scripts/generate_matching_corpus.py --font '<dossier>/DejaVuSans.ttf'
$Work = (New-Item -ItemType Directory -Force .cache/phase2a3).FullName
$Scripts = (Resolve-Path ai_lab/scripts).Path
$Algorithms = (Resolve-Path ai_lab/document_experiments).Path
$Corpus = (Resolve-Path ai_lab/datasets/synthetic/catalog-matching-v1).Path
docker run --rm --network none --cpus 2 --memory 2048m -e PYTHONPATH=/app `
  --mount "type=bind,source=$Scripts,target=/lab/scripts,readonly" `
  --mount "type=bind,source=$Algorithms,target=/app/ai_lab/document_experiments,readonly" `
  --mount "type=bind,source=$Corpus,target=/corpus,readonly" `
  --mount "type=bind,source=$Work,target=/results" stockpilot-documents-demo-document-worker `
  python /lab/scripts/extract_matching_fixtures.py /corpus/manifest.json /results/ocr-geometric.json
& $Py ai_lab/scripts/benchmark_catalog_matching.py --split train --output .cache/phase2a3/development
& $Py ai_lab/scripts/benchmark_catalog_matching.py --split test --ocr .cache/phase2a3/ocr-geometric.json --output docs/phase_2a_3_results
$env:PYTHONUTF8 = '1'
'Bghit 3 karton cahier 96p o 2 boitat stylo bleu.' | & $Py ai_lab/scripts/review_order_text.py
```

## Décision pour la phase 2B

**GO pour une comparaison expérimentale des embeddings multilingues et du
reranking.** Utiliser cette baseline lexicale, conserver les contrôles
commercialement discriminants et mesurer le rappel, les abstentions et les
erreurs à couverture comparable. Les résultats justifient la recette
assistée. Ils laissent la validation humaine obligatoire et le déploiement
commercial conditionné à un corpus autorisé et à la comparaison terrain.
