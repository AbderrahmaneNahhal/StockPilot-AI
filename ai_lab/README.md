# Laboratoire IA StockPilot

## Checkpoints et corpus en Phase 2C.1

Les chargeurs PyTorch vérifient la provenance locale, l’emplacement et le SHA‑256
avant de lire un checkpoint avec `weights_only=True`. Les cinq `best.pt` de 2C
utilisent les empreintes du rapport gelé. Les nouveaux checkpoints issus d’un
entraînement local autorisé enregistrent leur empreinte dans un registre ignoré
par Git. Les anciens `last.pt` hors registre et les artefacts tiers sont refusés.
Le registre local constitue une frontière de confiance et doit être protégé en
écriture avec les résultats de référence. Le profil PyTorch historique reste
isolé des entrées non fiables. [Avis officiel PyTorch](https://github.com/pytorch/pytorch/security/advisories/GHSA-v32g-mr63-3j83)

`scripts/calibration_integrity.py` crée et vérifie un manifeste de fixtures
synthétiques réparties entre développement, calibration et confirmation. Cette
validation ne lance ni calibration ni entraînement. [Protocole indépendant](../docs/AI_EXPERIMENTATION_PLAN.md#protocole-préparé-en-phase-2c1-pour-une-future-calibration-indépendante)

Le laboratoire est indépendant de l’API FastAPI. Les fixtures publiées sont
fictives et les poids des expériences documentaires restent dans `models/`.
Les profils Windows x64 utilisent CPython 3.11 et des roues verrouillées par
version et SHA-256. Le profil CPU est le profil de référence pour reproduire
les essais. CUDA est une accélération facultative.

## Évaluation documentaire E1

Le corpus `datasets/synthetic/documents-v1/` contient les pièces PDF, PNG et
JPEG fictives, leur vérité terrain et un manifeste contrôlé par le validateur
existant. Le générateur `scripts/generate_documents.py` utilise les versions de
`configs/documents-corpus.lock` et la police DejaVu Sans 2.37. L’évaluateur
appelle les adaptateurs documentaires de production dans l’image CPU du worker,
en conteneur sans réseau et sans base métier. Il exporte les résultats JSON et
CSV avec une comparaison appariée entre texte PDF natif et OCR forcé.
[Corpus](datasets/synthetic/documents-v1/manifest.json) ·
[Commandes de reproduction](../docs/PHASE_2A_1_REPORT.md#19-commandes-de-reproduction) ·
[Mesures finales](../docs/phase_2a_1_results/test.json)

Pour reconstruire le corpus, fournir le TTF DejaVu Sans 2.37 correspondant à
l’empreinte du manifeste. Les pièces fournies évitent toute installation
supplémentaire pour la recette. Les tests du laboratoire documentaire requièrent
les dépendances du backend et se lancent avec son Python de développement.

```powershell
& .\backend\.venv\Scripts\python.exe -m pip install -r ai_lab/configs/documents-corpus.lock
& .\backend\.venv\Scripts\python.exe ai_lab/scripts/generate_documents.py --font '<dossier>/DejaVuSans.ttf'
& .\backend\.venv\Scripts\python.exe ai_lab/scripts/validate_dataset.py ai_lab/datasets/synthetic/documents-v1/manifest.json
& .\backend\.venv\Scripts\python.exe -m pytest -q ai_lab/tests
```

Le champ `train` sert au développement de la baseline et aux ablations.
`validation` et `calibration` sont des réserves identifiées pour le protocole.
Le champ `test` est gelé. Les résultats décrivent uniquement des pièces
synthétiques et la mesure en condition de saisie réelle reste à mener.

## Expérience documentaire E1b

`documents-v1` reste intact et sert au développement et à la régression.
`documents-v2` est un nouveau lot synthétique avec douze pièces de test
issues de gabarits différents. PP-OCRv5 et les VLM possèdent des environnements
isolés et des fichiers de poids vérifiés un par un. Les conteneurs d’inférence
montent les seules données autorisées et utilisent `--network none`.
Les sorties brutes restent sous `results/phase_2a_2/`. Les métriques et
exemples sélectionnés sont publiés dans `docs/phase_2a_2_results/`.
[Installation et campagnes](../docs/PHASE_2A_2_REPORT.md#19-reproduction) ·
[Manifestes du nouveau lot](datasets/synthetic/documents-v2/manifest.json)

## Expérience de rapprochement catalogue E1c

`datasets/synthetic/catalog-matching-v1/` contient le catalogue fictif, les
pièces gelées et les messages de travail synthétiques. Les benchmarks
exercent PostgreSQL sur une base de test isolée et distinguent le classement
sur annotations du classement après extraction réelle.
[Commandes et rapport](../docs/PHASE_2A_3_REPORT.md#reproduction-locale) ·
[Résultats](../docs/phase_2a_3_results/matching.csv)

## Expérience E2 de recherche hybride

`datasets/synthetic/catalog-retrieval-v1/` contient des formulations gelées
et des rendus de produits séparés par rôle. Le verrou E2 couvre E5, BGE-M3,
SigLIP 2 et le reranker conditionnel. Les poids locaux et sorties brutes se
trouvent dans les répertoires ignorés. La recherche utilise pgvector dans une
base isolée et une fusion RRF, avec des métriques appariées au lexical.
[Rapport et reproduction](../docs/PHASE_2B_REPORT.md) · [Résultats](../docs/phase_2b_results/comparaison.csv)

## Expérience E3 d’adaptation supervisée

Le laboratoire 2C utilise `datasets/synthetic/catalog-adaptation-v1/` et
`configs/phase_2c/protocol.json`. Les scripts de génération, sélection, apprentissage,
reprise et évaluation couvrent E5 gelé, LoRA, dégel partiel, reranking et extraction.
L’évaluation indexe les produits de chaque essai dans un espace propre sur la
base de régression isolée. E5 pré-entraîné demeure le modèle de recette.
[Commandes locales](../docs/PHASE_2C_REPORT.md#reproduction-locale) ·
[Fiche du modèle](../docs/PHASE_2C_MODEL_CARD.md) · [Métriques](../docs/phase_2c_results/comparaison.csv)

| Emplacement | Contenu |
| --- | --- |
| `configs/` | Verrous CPU/CUDA, client PostgreSQL optionnel et profils Compose |
| `scripts/` | Qualification PyTorch et validation des datasets |
| `datasets/` | Guide de collecte, manifeste et fixtures synthétiques |
| `benchmarks/` | Mesure pgvector, tests pg_trgm et contrôle des index restaurés |
| `../backend/alembic/versions/` | Révision pgvector consolidée avec les migrations métier |
| `tests/` | Contrôles du format, des droits et des fuites entre splits |

## Installation CPU ou GPU sur Windows

Les commandes partent de la racine du dépôt. Pour le CPU, prévoir 124 Mo de
téléchargement pour PyTorch. Pour la Quadro P2000 sous Windows, la roue
`2.14.1+cu126` pèse 2,60 Go. Choisir `cpu` si ce téléchargement est
disproportionné. Les seuils d’espace ci-dessous couvrent le cache, le
dépaquetage et le venv. Le binaire CUDA 12.6 a été exécuté sur Pascal
`sm_61` avec le pilote 573.71. La version affichée par `nvidia-smi`
est une capacité du pilote.
[Versions PyTorch](https://pytorch.org/get-started/previous-versions/) ·
[Matrice de compilation PyTorch](https://github.com/pytorch/pytorch/blob/main/RELEASE.md)

```powershell
$TorchFlavor = 'cpu'  # Pour la P2000 qualifiée, choisir 'cu126'.
$LabVenv = if ($TorchFlavor -eq 'cpu') { 'ai_lab/.venv' } else { 'ai_lab/.venv-gpu' }
$DiskReserve = if ($TorchFlavor -eq 'cpu') { 2GB } else { 12GB }
$WheelName = 'torch-2.14.1+{0}-cp311-cp311-win_amd64.whl' -f $TorchFlavor
$WheelUri = "https://download-r2.pytorch.org/whl/$TorchFlavor/" + $WheelName.Replace('+', '%2B')
$WheelCache = New-Item -ItemType Directory -Force .cache/phase21/wheels
$WheelPath = Join-Path $WheelCache.FullName $WheelName
$ExpectedBytes = if ($TorchFlavor -eq 'cpu') { 123978347 } else { 2602753280 }
$FreeBytes = [System.IO.DriveInfo]::new($WheelCache.Root.Name).AvailableFreeSpace
Write-Output "Roue $TorchFlavor : $ExpectedBytes octets. Espace libre : $FreeBytes octets."
if ($FreeBytes -lt $DiskReserve) { throw 'Espace insuffisant pour ce profil' }
if (!(Test-Path -LiteralPath $WheelPath) -or (Get-Item -LiteralPath $WheelPath).Length -ne $ExpectedBytes) {
    curl.exe -fSsL --retry 2 --output $WheelPath $WheelUri
    if ($LASTEXITCODE -ne 0) { throw 'Téléchargement de la roue échoué' }
}
py -3.11 -m venv $LabVenv
if ($LASTEXITCODE -ne 0) { throw 'Création du venv échouée' }
$LabPython = Join-Path $LabVenv 'Scripts/python.exe'
& $LabPython -m pip install --require-hashes --index-url https://pypi.org/simple `
    --find-links $WheelCache.FullName -r ('ai_lab/configs/torch-{0}-win311.lock' -f $TorchFlavor)
if ($LASTEXITCODE -ne 0) { throw 'Installation PyTorch échouée' }
& $LabPython -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dépendances incohérentes' }
$TorchProfile = if ($TorchFlavor -eq 'cpu') { 'cpu' } else { 'gpu' }
& $LabPython ai_lab/scripts/qualify_torch.py --profile $TorchProfile
```

Le benchmark effectue un produit matriciel `1024×1024` suivi d’un ReLU en
FP32. Il compare chaque sortie à la référence CPU FP64 et mesure la
latence après chauffe. Le chronométrage CUDA synchronise le GPU et exclut
les transferts des entrées et des sorties. Les mesures mémoire couvrent
l’allocateur PyTorch. Le message relatif à NumPy est attendu pour cet
ensemble de dépendances. Si le calcul GPU ou sa vérification échoue,
utiliser le profil CPU.

## Jeux de données et benchmark PostgreSQL

```powershell
& ai_lab/.venv/Scripts/python.exe -m unittest discover -s ai_lab/tests -v
& ai_lab/.venv/Scripts/python.exe ai_lab/scripts/validate_dataset.py ai_lab/datasets/synthetic/manifest.json
& ai_lab/.venv/Scripts/python.exe -m pip install --require-hashes -r ai_lab/configs/postgres-win311.lock
```

Le benchmark PostgreSQL nécessite la copie Debian et la révision Alembic
décrites dans le [runbook](../docs/PHASE_2_1_POSTGRES_RUNBOOK.md). Il génère
des vecteurs à graine fixe, vérifie la concordance du Top-10 avec un calcul
indépendant, puis mesure le temps aller-retour SQL. Chaque taille utilise
une table temporaire dans une transaction. Les fichiers de connexion,
résultats privés, datasets réels, caches et poids restent locaux.

Pour une future campagne, garder un manifeste par exécution avec les
versions et empreintes du code, du dataset, des poids, des prompts, du
prétraitement et des paramètres. Conserver le profil matériel, les graines,
le plan de mesure, les résultats bruts et les motifs d’abstention. Publier
seulement des agrégats et artefacts autorisés.
[Protocole expérimental](../docs/AI_EXPERIMENTATION_PLAN.md)
