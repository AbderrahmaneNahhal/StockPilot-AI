# Phase 2A.1 · Pipeline documentaire StockPilot AI

**7 décembre 2026 · Recette technique isolée**

## 1. Résumé exécutif

« Documents intelligents » couvre l’import d’une facture fournisseur ou d’un
bon de livraison, le traitement asynchrone, l’aperçu avec preuves, la correction
et la validation d’une révision. La recette a exercé PDF natif, PDF scanné,
photo et pièce hybride. Le pipeline est réutilisable comme baseline de comparaison.
Le jeu test synthétique atteint **73,94 % de champs exacts** et **90,70 % de F1
de détection de lignes**. Les photos difficiles et les documents arabes exigent
une revue attentive. La validation clôt uniquement la pièce documentaire.

## 2. État initial

La phase 2.3 avait mis en service PostgreSQL 17.12 Debian, pgvector 0.8.7 et
pg_trgm 1.6. La référence comptait 141 tests backend, 55 frontend, 27 scénarios
Chromium et 9 tests de laboratoire. La migration documentaire a été appliquée
à la recette isolée. Les empreintes des tables, images, `.env` et clé JWT de la
pile principale ont été comparées avant et après la régression Chromium.
[Rapport de bascule 2.3](PHASE_2_3_REPORT.md)

## 3. Architecture réellement implémentée

```mermaid
flowchart LR
    UI[React] --> API[FastAPI · module documents]
    API --> PG[(PostgreSQL · documents et tentatives)]
    API --> Storage[(Volume privé)]
    PG --> Worker[Worker documentaire CPU]
    Worker --> Decode[Sous-processus PDFium / Tesseract]
    Decode --> Storage
    Worker --> PG
    Worker --> Catalog[Lecture catalogue et fournisseurs]
    Lab[Laboratoire E1] --> Decode
```

Le backend contrôle l’import puis enregistre la tâche. Le décodeur s’exécute
hors de la transaction et du serveur FastAPI. Les composants métier existants
fournissent l’identité, les permissions, l’audit et la conversion de stock.
Le laboratoire appelle les mêmes moteurs et règles sur fichiers, sans DB métier.

## 4. Technologies et versions observées

| Composant | Version de recette |
| --- | --- |
| Python Docker et hôte Windows | 3.11.18 et 3.11.9 |
| PostgreSQL / pgvector / pg_trgm | 17.12 / 0.8.7 / 1.6 |
| FastAPI / Pydantic / SQLAlchemy / Alembic | 0.165.0 / 2.14.4 / 2.0.58 / 1.20.1 |
| pypdfium2 / PDFium / Pillow | 5.15.2 / 159.0.8149.0 / 12.3.0 |
| Tesseract / packages Debian `fra`, `ara`, `osd` | 5.5.0 (`5.5.0-1+b1`) / `1:4.1.0-2` |
| Frontend et tests navigateur | React 19.3.1 / TypeScript 5.9.3 / Vite 7.3.8 / Playwright 1.65.1 |
| Génération des pièces | ReportLab 4.4.10 / arabic-reshaper 3.0.0 / python-bidi 0.6.7 / DejaVu Sans 2.37 |

Les empreintes SHA-256 des trois modèles Tesseract et la version de la
plateforme Linux figurent dans l’export final. Le verrou npm précise les
versions patch du frontend. [Résultats JSON](phase_2a_1_results/test.json) ·
[Verrou frontend](../frontend/package-lock.json)

## 5. Justification technique

`pypdf` est compatible avec Python 3.11 et distribué sous BSD-3-Clause. Son
extraction de texte et son mode de mise en page ont été examinés pour la lecture
native. `pypdfium2` a été retenu pour obtenir le texte, les coordonnées de
glyphes et le rendu statique avec le même moteur. Le binding propose Apache-2.0
ou BSD-3-Clause, et PDFium est sous licence de type BSD avec avis de dépendances.
Tesseract est sous Apache-2.0 et expose les coordonnées et scores par mot via TSV.
L’image du worker contient les modèles OCR français, arabe et orientation.
[pypdf](https://pypdf.readthedocs.io/en/stable/user/extract-text.html) ·
[pypdfium2 et PDFium](https://pypi.org/project/pypdfium2/5.15.2/) ·
[Tesseract](https://tesseract-ocr.github.io/tessdoc/)

## 6. Migrations PostgreSQL

`d2a100000001` succède à `a21e5173b804` et ajoute `documents`,
`document_attempts`, leurs index, clés étrangères et contraintes. Les écritures
d’audit réutilisent `audit_events`. Le retour arrière conserve la base et le
volume documentaires pour éviter de perdre les corrections ou les originaux.
Pour une bascule principale, prévoir une sauvegarde PostgreSQL et une copie
coordonnée des médias et du volume privé pendant une fenêtre approuvée.
En cas de retour à l’ancienne version applicative, restaurer la sauvegarde
pré-migration sur une pile parallèle et conserver la pile migrée pour reprise.
[Migration](../backend/alembic/versions/d2a100000001_document_pipeline.py) ·
[Procédure de sauvegarde et de reprise](PHASE_2_1_POSTGRES_RUNBOOK.md)

## 7. File de tâches

La ligne documentaire sert d’entrée de file. Le worker prend la plus ancienne
ligne disponible avec `FOR UPDATE SKIP LOCKED`, crée une tentative numérotée
et pose un bail horodaté par PostgreSQL. La lecture OCR et le rendu se déroulent
entre des transactions courtes. Toute mise à jour de progression ou publication
reprend le verrou et vérifie l’identité de la tentative active et la validité
du bail. Les fichiers de travail sont isolés par UUID de tentative. L’API sert
les pages de la tentative publiée.

Le budget initial est de trois tentatives. Un arrêt par SIGTERM interrompt
le sous-processus et remet le document en file dans la limite du budget.
Une disparition brutale est récupérée à l’expiration du bail. Le délai du
document est de 150 s et le bail ajoute une marge de 15 s. Un échec explicite,
dont un timeout, demande une relance autorisée. Le conteneur traite un document
à la fois avec 1 CPU, 1 Gio, 64 PID et un seul thread OCR. Un contrôle du dernier
passage dans la boucle alimente l’état Docker. [File](../backend/app/modules/documents/queue.py) ·
[Worker](../backend/app/modules/documents/worker.py)

## 8. Pipeline d’extraction

Pour chaque page, la couche native est retenue à partir de 30 caractères,
5 jetons positionnés, 55 % de caractères alphanumériques et au plus 5 %
de caractères de remplacement ou de la zone privée BMP. Les pages dépassant
18 000 caractères internes basculent vers l’OCR. Un PDF hybride peut donc
utiliser les deux moteurs dans la même tentative. Les images sont contrôlées
et réorientées par EXIF, redimensionnées avec un maximum de 2 300 px sur le
grand côté avant traitement, compositées sur fond blanc et converties en gris.
Le contraste est étiré et la correction d’inclinaison jusqu’à ±8° est retenue
si la projection des lignes est suffisamment améliorée. Une rotation de 90°,
180° ou 270° peut être reprise après OSD sur une page peu reconnue. La perspective
et le bruit restent des facteurs de dégradation mesurés.

Le moteur OCR `fra+ara` fournit mots, positions et scores. La preuve d’un
champ conserve son texte, sa page, son rectangle normalisé, son moteur et le
plus faible score des mots qui la composent. Les preuves natives ont un score
vide. Les scores OCR servent à l’inspection et n’ont pas de calibration métier.
Les règles reconnaissent les en-têtes et les colonnes par libellés et géométrie,
normalisent les valeurs via Pydantic et les nombres via `Decimal`. Les états
`FOUND`, `AMBIGUOUS` et `MISSING` sont conservés avec les valeurs brutes et les
occurrences contradictoires. Une valeur introuvable reste vide. [Décodage](../backend/app/modules/documents/decode.py) ·
[Extraction structurée](../backend/app/modules/documents/extract.py)

Les contrôles rapprochent exactement SKU, code-barres ou référence d’un
fournisseur identifié. Ils demandent une revue si plusieurs candidats existent.
La conversion réutilise le facteur et la précision à six décimales du stock.
La quantité, le prix, la remise en pourcentage, les montants et les totaux
sont vérifiés avec arrondi `ROUND_HALF_UP` au centime et tolérance de 0,01.
Les montants de contrôle restent dans une section calculée. Le rapprochement
ne crée aucun produit et les corrections restent dans le document. [Contrôles](../backend/app/modules/documents/checks.py)

## 9. Stockage documentaire

Limites par défaut de 5 Mio, 12 pages et 18 mégapixels. Le contrôle de PDF
borne les dimensions à 144 DPI et le décodage a un délai propre. Le type MIME,
l’extension et la signature doivent concorder. Les images animées, fichiers
illisibles et PDF chiffrés sont refusés. La déduplication compare SHA-256 au
sein du compte importateur. Un doublon renvoie le document existant et son
statut. Le même contenu importé par deux comptes reste cloisonné et crée
deux pièces distinctes.

Le volume `document_storage` stocke les originaux par UUID et les pages par
tentative. Le nom fourni reste informatif et ne compose aucun chemin de fichier.
Les originaux sont servis comme pièces jointes binaires et l’aperçu est un PNG
authentifié. Les réponses privées interdisent la mise en cache. Une sauvegarde
cohérente doit conserver ensemble PostgreSQL et `document_storage`.

## 10. Interface utilisateur

La liste peut être recherchée par nom et filtrée par statut et type. Le détail
affiche l’historique des tentatives et le nombre réel de pages terminées.
L’aperçu et les champs sont côte à côte sur ordinateur et empilés sur mobile.
La sélection d’une preuve ouvre la bonne page et surligne la zone quand sa
position est disponible. Les champs et lignes sont modifiables, les alertes
sont recalculées à l’enregistrement et les corrections sont historisées.
La validation exige la version affichée et une confirmation des alertes
résiduelles. Une réponse `409` protège une révision plus récente. [Captures](phase_2a_1_captures/)

## 11. Corpus synthétique

20 pièces, dont 6 de développement, 1 de validation du format, 1 réservée à
la calibration future et 12 de test. Les familles Atelier, Orbite, Quartz,
Horizon et Prisme ne traversent pas les splits. Les pièces couvrent français,
arabe et mixte, factures et bons, PDF natifs, scannés et hybrides, PNG et JPEG.
Les variantes dégradées combinent une résolution réduite, du flou, une rotation,
une compression et une transformation de perspective, qui peut couper le bord
de certains tableaux comme lors d’une prise de vue. Les données incluent
des cellules absentes, des valeurs ambiguës et un total arithmétiquement faux.

Les scénarios déclarent les quantités, montants et références avant rendu.
Chaque annotation contient une transcription par page, des preuves textuelles
avec offsets, les valeurs métier de référence et l’empreinte de la pièce.
Deux générations sur le poste ont produit le même SHA-256 du JSONL.
[Manifeste](../ai_lab/datasets/synthetic/documents-v1/manifest.json) ·
[Vérité terrain](../ai_lab/datasets/synthetic/documents-v1/examples.jsonl) ·
[Générateur](../ai_lab/scripts/generate_documents.py)

## 12. Protocole expérimental

- Comparaison appariée des quatre PDF natifs en lecture native et en OCR
  forcé. Mesure de la configuration produit sur les douze pièces du test.
  L’ablation du prétraitement est limitée au jeu de développement.
- Le CER et le WER agrègent les distances de Levenshtein par caractère et
  mot, après NFKC et normalisation des espaces, en conservant la casse,
  les accents et les signes. Les transcriptions et les erreurs sont exportées.
- Les lignes sont appariées sur la même page, d’abord par référence exacte,
  puis sur une désignation à ≥80 % de similarité d’édition. Chaque ligne
  participe une fois. Les ex æquo donnent priorité à la similarité puis à
  la proximité des rangs. Une détection correcte compte au F1 des lignes même
  si certains champs sont erronés. Les champs monétaires et de quantité sont
  comparés par valeur `Decimal`.
- Les champs exacts et le taux d’absence utilisent les valeurs attendues et
  renseignées au dénominateur. Les erreurs critiques mesurent les valeurs
  fausses renseignées sur numéro, date, totaux, référence, quantité, unité,
  prix ou montant. L’échec critique inclut aussi les absences sur ces champs.
- Le p95 utilise le rang supérieur. Les temps concernent rendu, lecture/OCR
  et règles, hors API, file et revue humaine. Linux mesure les pics RSS du
  processus Python et de ses enfants séparément, sans les additionner.
  Le conteneur de mesure est limité à 1 CPU et 1 Gio, avec réseau désactivé.

Les règles ont été gelées avant la mesure du test. Les résultats sont des
constats sur ce lot synthétique. Aucun chronométrage d’opérateur n’a été fait.
[Évaluateur](../ai_lab/scripts/evaluate_documents.py)

## 13. Résultats expérimentaux

| Campagne | Pièces | CER | WER | Champs exacts | Précision / rappel / F1 lignes | Médiane / p95 par pièce |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Pipeline complet | 12 | 8,49 % | 12,78 % | 73,94 % | 97,50 % / 84,78 % / 90,70 % | 0,55 / 1,19 s |
| Tesseract en production, sous-ensemble OCR | 8 | 10,21 % | 16,83 % | 65,78 % | 96,15 % / 78,13 % / 86,21 % | 0,69 / 1,19 s |
| Lecture native, jeu apparié | 4 | 4,59 % | 3,51 % | 92,92 % | 100 % / 100 % / 100 % | 0,07 / 0,08 s |
| OCR forcé, mêmes quatre PDF | 4 | 7,96 % | 11,84 % | 81,42 % | 100 % / 92,86 % / 96,30 % | 0,56 / 0,63 s |

Sur le pipeline complet, l’exactitude par champ de ligne est de 67,39 % pour
les références, 57,78 % pour les quantités, 77,78 % pour les unités et 67,57 %
pour les montants. Le taux de champs manquants est de 22,07 %. Le taux de
valeurs critiques erronées est de 5,75 % et atteint 27,97 % avec les absences.
Le p95 par page est de 0,92 s, et le pic RSS observé est d’environ 122 Mio.

Sur la photo française dégradée du jeu de développement, l’ablation du
prétraitement donnait 137 éditions de caractères et 7 champs exacts sur 36.
Le pipeline retenu donne 53 éditions et 19 champs exacts sur 36. La photo
mixte de développement donne 26 champs exacts sur 29 avec prétraitement
et 27 sur 29 sans prétraitement. [Détail test JSON](phase_2a_1_results/test.json) ·
[Agrégats test CSV](phase_2a_1_results/test.csv) ·
[Ablation développement](phase_2a_1_results/train.json)

## 14. Résultats détaillés

| Strate | Pièces | CER | WER | Champs exacts | F1 lignes | Champs manquants |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Français | 4 | 1,74 % | 4,43 % | 89,55 % | 100 % | 9,70 % |
| Arabe | 4 | 20,16 % | 27,13 % | 54,10 % | 81,48 % | 37,70 % |
| Mixte | 4 | 5,11 % | 7,30 % | 76,67 % | 88,89 % | 20,00 % |
| PDF scanné | 4 | 7,90 % | 12,20 % | 84,83 % | 97,14 % | 11,03 % |
| Photo difficile | 3 | 14,95 % | 24,76 % | 37,74 % | 63,16 % | 61,32 % |
| PNG | 1 | 1,86 % | 6,67 % | 83,33 % | 100 % | 16,67 % |
| Facture | 9 | 8,38 % | 12,54 % | 73,17 % | 89,86 % | 23,17 % |
| Bon de livraison | 3 | 9,12 % | 14,29 % | 79,17 % | 94,12 % | 14,58 % |

L’export donne aussi les strates par qualité, nombre de lignes, moteur et
croisements avec la langue. Les effectifs restent faibles et une pièce peut
peser fortement dans une strate. [Agrégats CSV](phase_2a_1_results/test.csv)

## 15. Exemples d’erreurs rencontrées

- Le PDF natif arabe contient des références latines remontées dans un ordre
  différent, par exemple `FICT-A104` extrait comme `104A-FICT`. La détection
  de ligne a réussi sur la désignation dans ce cas.
- Le scan arabe a lu `2026-11-14` comme `2026-11-04` et a omis des totaux.
- Une photo française a lu `FICT-B205` comme `FICT-8205`. Des quantités et
  remises sont restées vides sur cette pièce.
- La photo mixte difficile n’a produit aucune ligne appariée. La photo
  arabe avec quantité et unité ambiguës n’a récupéré que deux des cinq lignes.

## 16. Tests automatisés

| Suite | Résultat |
| --- | --- |
| Pytest backend sur PostgreSQL isolé | 154 réussis, dont 13 documentaires |
| Vitest | 58 réussis, dont 3 documentaires |
| Playwright Chromium 1B/1C | 27 réussis et preuves de préservation de la pile principale |
| Playwright documentaire sur Docker isolé | 4 réussis, dont import natif, scan, photo, hybride, rôles et conflit concurrent |
| Laboratoire | 11 réussis, dont 2 d’évaluation documentaire |
| TypeScript, Vite et image frontend | Réussis |

Les tests documentaires couvrent limites, signatures, doublons, permissions,
original, preuves, OCR en échec, timeout, bail repris, résultat obsolète,
correction et validation. Le test backend vérifie la stabilité du nombre de
mouvements de stock autour du parcours documentaire. Pytest signale un
avertissement de dépréciation préexistant pour `TestClient` et `httpx`.

Le test de reprise a interrompu volontairement le conteneur de recette par
SIGKILL avec une pièce scannée de douze pages en cours. L’API est restée prête
et a refusé l’aperçu tant que le résultat était incomplet. Après 47,812 s avec
le délai de test à 24 s, les douze pages ont été publiées et l’empreinte de
l’original était identique. L’historique contient une tentative `INTERRUPTED`
suivie d’une tentative `SUCCEEDED`. Un PDF scanné validé et son aperçu OCR
restaient accessibles après remplacement des conteneurs API et worker.
[Vérification de reprise](phase_2a_1_results/restart-verification.json)

## 17. Revue de sécurité

- ADMIN a accès au périmètre documentaire complet. STOCK_MANAGER accède aux
  pièces qu’il importe. SALES_AGENT et CUSTOMER sont refusés. L’API contrôle
  la propriété sur la liste, le détail, l’original, les pages et toutes les
  mutations. Le worker revérifie le rôle et l’activité du propriétaire.
- Les fichiers sont traités en données non fiables. Aucun formulaire ni
  script PDF n’est exécuté, l’aperçu est un rendu raster et les champs sont
  affichés comme texte React. Les décodeurs ne reçoivent ni chaîne DB ni JWT.
- La vérification des imports est limitée à deux sous-processus simultanés.
  Le worker n’a aucun port exposé, fonctionne sur le réseau interne, avec
  système de fichiers de conteneur en lecture seule, utilisateur sans privilège
  et volume partagé dédié. Linux applique aussi des limites au décodeur.
- Les journaux de traitement enregistrent identifiants, état et codes d’erreur.
  Les corrections en base enregistrent acteur, version et valeurs avant/après.
  Les tableaux et champs de la revue sont bornés et les accès répondent `404`
  en cas d’identifiant d’une pièce hors du périmètre.

## 18. Captures d’écran

- [Liste des documents](phase_2a_1_captures/01-liste-documents.png)
- [Revue PDF natif et preuve positionnée](phase_2a_1_captures/02-revue-pdf-natif.png)
- [Revue du PDF scanné et preuve OCR](phase_2a_1_captures/03-ocr-pdf-scanne.png)
- [Revue de la photo sur mobile](phase_2a_1_captures/04-revue-photo-mobile.png)
- [Document validé sur mobile](phase_2a_1_captures/05-validation-mobile.png)

## 19. Commandes de reproduction

Depuis la racine dans PowerShell, avec le Python 3.11 du backend et Docker Desktop.
La clé et les comptes fictifs sont créés dans `.cache/documents-demo/`.

```powershell
$Py = '.\backend\.venv\Scripts\python.exe'
$Demo = @('--env-file', 'ai_lab/configs/documents-demo.env', '-p', 'stockpilot-documents-demo', '-f', 'docker-compose.yml', '-f', 'ai_lab/configs/documents-demo.compose.yml', '--profile', 'documents')
& $Py scripts/prepare_document_demo.py
docker compose @Demo build backend frontend document-worker
docker compose @Demo up -d --wait postgres
docker compose @Demo run --rm --no-deps backend alembic upgrade head
& $Py scripts/prepare_document_demo.py --seed
docker compose @Demo up -d --wait backend frontend document-worker
docker compose @Demo ps
```

Ouvrir la démonstration et utiliser les identifiants fictifs du fichier local
`.cache/documents-demo/playwright.local.json`. Importer `fictif-dev-fr-native.pdf`,
`fictif-dev-fr-scan.pdf` ou `fictif-dev-mix-photo.jpg`, corriger un champ, puis
confirmer les alertes résiduelles et valider. `fictif-dev-fr-hybride.pdf` permet
de comparer le texte natif en page 1 et l’OCR en page 2.
[Démonstration](http://127.0.0.1:55181/#documents) ·
[Pièces fictives](../ai_lab/datasets/synthetic/documents-v1/)

```powershell
docker compose @Demo stop document-worker
docker compose @Demo up -d --wait document-worker
docker compose @Demo restart document-worker
& $Py scripts/prepare_document_demo.py --test-run
$env:STOCKPILOT_E2E_CONFIG = (Resolve-Path .cache/documents-demo/playwright.run.json).Path
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path (Get-Location) '.cache/playwright'
Push-Location frontend
# Lors de la première recette sur le poste : npm.cmd ci, puis
# node node_modules/@playwright/test/cli.js install chromium
node node_modules/@playwright/test/cli.js test --config=playwright.config.mjs
Pop-Location
& $Py scripts/verify_document_restart.py
```

Le dernier script interrompt volontairement le worker **de recette** lors du
traitement d’une pièce fictive de douze pages et vérifie la publication d’une
seule tentative réussie après reprise. Pour le démarrage principal, construire
les images puis exécuter `alembic upgrade head` seulement pendant la procédure
de sauvegarde autorisée. Le worker s’active avec `docker compose --profile
documents up -d --wait document-worker`.

Pour rejouer l’évaluation dans les mêmes conditions de conteneur, utiliser le
jeu publié. Les tests de développement prennent `--split train` et les mesures
finales `--split test`.

```powershell
$LabScripts = (Resolve-Path ai_lab/scripts).Path
$Corpus = (Resolve-Path ai_lab/datasets/synthetic/documents-v1).Path
$Results = (New-Item -ItemType Directory -Force .cache/documents-benchmark).FullName
docker run --rm --network none --cpus 1 --memory 1024m --env PYTHONPATH=/app --mount "type=bind,source=$LabScripts,target=/lab/scripts,readonly" --mount "type=bind,source=$Corpus,target=/corpus,readonly" --mount "type=bind,source=$Results,target=/results" stockpilot-documents-demo-document-worker python /lab/scripts/evaluate_documents.py /corpus/manifest.json --split test --output /results
```

## 20. Limites restantes

Les formats de tableau non conventionnels, cellules fusionnées, documents
arabes difficiles et photos dégradées restent les principaux cas de reprise
manuelle. Le choix de moteur repose sur la couche texte par page et peut manquer
une région scannée dans une page déjà pourvue de texte. Les contrôles s’appuient
sur les conditionnements et références exacts connus. Le rapprochement par
alias et la recherche sémantique relèvent des phases suivantes.

La démonstration a évalué des documents synthétiques, sans échantillon commercial
autorisé ni comparaison avec la saisie humaine. La politique de rétention et la
sauvegarde coordonnée du nouveau volume doivent être décidées avant exploitation
sur des pièces réelles. Le worker Compose utilise le rôle PostgreSQL du monolithe
en recette. Le rôle SQL dédié relève de la préparation à l’exploitation.
Les tests fonctionnels ont observé la disponibilité de
l’API autour du worker, sans établir de budget de charge métier à long terme.

## 21. Préparation de la comparaison VLM

Le contrat `OcrEngine` fournit des pages et jetons avec provenance. Le contrat
`Extraction` fournit les champs structurés avec preuves et statuts. Un moteur
de tableau, Docling, PaddleOCR, PP-Structure ou un VLM peut être évalué sur le
même split en convertissant ses sorties vers ces contrats. La mesure de texte
par page et la mesure métier par champ restent distinctes. Conserver manifeste,
annotations et métriques, et évaluer séparément les erreurs critiques, les
abstentions, les ressources et les coûts de revue.

## 22. Fichiers créés et modifiés

- Backend documentaire dans `backend/app/modules/documents/`, migration
  `d2a100000001`, API v1, permissions, configuration, conversion de référence,
  dépendances et cibles Docker.
- Frontend dans `frontend/src/pages/Documents.tsx`, `frontend/src/features/documents/`,
  `frontend/src/types/documents.ts` et `frontend/src/documents.css`, avec
  raccordement à la navigation existante.
- Corpus, verrou de dépendances de génération, profils isolés et scripts dans
  `ai_lab/`. Scripts de préparation de la démo et vérification de reprise dans
  `scripts/`. Suites sous `backend/tests/`, `frontend/src/`, `frontend/e2e/` et
  `ai_lab/tests/`.
- Rapport, mesures JSON/CSV et captures dans `docs/`, avec mises à jour du
  README, de l’architecture IA, des décisions, du protocole et de la roadmap.

## 23. Recommandation pour la phase 2A.2

**GO pour une comparaison expérimentale ciblée** sur tableaux, arabe et
photos difficiles, en conservant ce jeu synthétique gelé comme référence de
régression et en préparant un lot terrain explicitement autorisé. **NO-GO
pour la validation automatique ou la mise en production documentaire en
l’état.** Le propriétaire doit autoriser le corpus réel et le déploiement,
des opérateurs doivent évaluer le temps de correction, et les erreurs critiques
sur le lot terrain doivent être mesurées avant toute extension d’usage.
