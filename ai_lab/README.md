# Laboratoire IA StockPilot

Le laboratoire est indépendant de FastAPI et de `backend/.venv`. Les
benchmarks n’utilisent aucun poids de modèle et les fixtures sont fictives.
Les profils Windows x64 utilisent CPython 3.11 et des roues verrouillées par
version et SHA-256. Le profil CPU est le profil de référence pour reproduire
les essais. CUDA est une accélération facultative.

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
