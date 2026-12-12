param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('init', 'calibrate', 'evaluate', 'down')]
    [string]$Stage,
    [ValidatePattern('^phase2d(?:-[a-z0-9]+)*$')]
    [string]$RunName = 'phase2d'
)

$ErrorActionPreference = 'Stop'
$PilotRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$PilotConfig = Join-Path $PilotRoot 'ai_lab/configs/phase_2d'
$PilotCorpus = Join-Path $PilotRoot 'ai_lab/datasets/synthetic/selective-orders-v1'
$env:COMPOSE_DISABLE_ENV_FILE = '1'
$env:PHASE2D_OUTPUT_DIR = Join-Path $PilotRoot ".cache/$RunName"
$PilotCompose = @('compose', '-p', 'stockpilot-phase2d', '-f', (Join-Path $PilotConfig 'compose.yml'))

function Invoke-PilotDocker {
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "Docker a échoué (code $LASTEXITCODE)." }
}

if ($Stage -eq 'down') {
    Invoke-PilotDocker @PilotCompose down
    return
}

$PilotProtocol = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $PilotConfig 'protocol.json') | ConvertFrom-Json
$PilotImages = @{
    backend = 'stockpilot-phase2c1-backend:latest'
    encoder = 'stockpilot-documents-demo-catalog-encoder:latest'
    postgres = 'pgvector/pgvector@sha256:b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd'
}
foreach ($PilotRole in $PilotImages.Keys) {
    $PilotImageId = Invoke-PilotDocker image inspect $PilotImages[$PilotRole] --format '{{.Id}}'
    if ($PilotImageId -ne $PilotProtocol.images.$PilotRole) { throw "Image locale inattendue pour $PilotRole." }
}

if ($Stage -eq 'init') {
    New-Item -Force -ItemType Directory $env:PHASE2D_OUTPUT_DIR | Out-Null
    Invoke-PilotDocker @PilotCompose up -d --no-build --pull never --wait --wait-timeout 80 postgres catalog-encoder
    Invoke-PilotDocker @PilotCompose run --rm --no-deps lab
    return
}

$PilotSplits = if ($Stage -eq 'calibrate') { @('development', 'calibration') } else { @('test') }
$PilotMounts = foreach ($PilotSplit in $PilotSplits) {
    $PilotFile = Join-Path $PilotCorpus "$PilotSplit.jsonl"
    '--volume'
    "${PilotFile}:/input/$PilotSplit.jsonl:ro"
}
Invoke-PilotDocker @PilotCompose run --rm --no-deps @PilotMounts lab python -m ai_lab.phase_2d.run $Stage
