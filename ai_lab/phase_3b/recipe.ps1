param(
    [Parameter(Mandatory=$true)]
    [ValidateSet("prepare", "initial", "resume", "outage", "stop", "demo")]
    [string]$Action
)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "../..")
$env:COMPOSE_DISABLE_ENV_FILE = "1"
$env:SPO_3B_ENABLE_LLM = "true"
$env:SPO_3A3_MODEL_FILE = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
$cfg = @("-p", "stockpilot-phase3b",
    "-f", "ai_lab/configs/phase_3a1/compose.yml",
    "-f", "ai_lab/configs/phase_3a2_2/compose.yml",
    "-f", "ai_lab/configs/phase_3a2_3/compose.yml",
    "-f", "ai_lab/configs/phase_3a3/llm.compose.yml",
    "-f", "ai_lab/configs/phase_3a3/compose.yml",
    "-f", "ai_lab/configs/phase_3a3/llm.cuda.yml",
    "-f", "ai_lab/configs/phase_3b/compose.yml")
function Recipe {
    docker compose @cfg @args
    if ($LASTEXITCODE -ne 0) { throw "Isolated Compose command failed." }
}
switch ($Action) {
    "prepare" {
        New-Item -ItemType Directory -Force .cache/phase3b/credentials,.cache/phase3b/ledger,.cache/phase3b/evidence,.cache/phase3b/frontend-dist | Out-Null
        docker build -t stockpilot-phase3b-control:local ai_lab/configs/phase_3b
        if ($LASTEXITCODE -ne 0) { throw "Agent image build failed." }
        docker run --rm --network none -v "${PWD}/.cache/phase3b/credentials:/credentials" -v "${PWD}/.cache/phase3b/ledger:/ledger" -v "${PWD}/ai_lab/phase_3a1:/recipe:ro" -v "${PWD}/ai_lab/phase_3a2_2:/retrieval-recipe:ro" -v "${PWD}/ai_lab/phase_3b:/agent-recipe:ro" --entrypoint python stockpilot-phase3b-control:local /agent-recipe/bootstrap.py
        if ($LASTEXITCODE -ne 0) { throw "Fixture identity preparation failed." }
        $env:VITE_RAG_RECIPE = "true"
        $env:VITE_AGENT_RECIPE = "true"
        Push-Location frontend
        try { npm.cmd run build -- --outDir ../.cache/phase3b/frontend-dist; if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." } }
        finally { Pop-Location }
        Recipe up -d --wait postgres
        foreach ($service in @("provision", "extension-init", "ai-migrate", "business-init")) { Recipe run --rm --no-deps $service }
        Recipe up -d --wait ai business encoder llm frontend
        Recipe run --rm --no-deps qualify python /agent-recipe/fixtures.py
    }
    "initial" { Recipe run --rm --no-deps qualify python /agent-recipe/qualify.py initial }
    "resume" {
        # Parent delegations expire after 20 seconds. Exercise a genuinely fresh grant.
        Start-Sleep -Seconds 21
        Recipe restart ai
        Recipe up -d --wait ai
        Recipe run --rm --no-deps qualify python /agent-recipe/qualify.py resumed
    }
    "demo" {
        node ai_lab/phase_3b/capture_demo.cjs
        if ($LASTEXITCODE -ne 0) { throw "Browser demonstration failed." }
    }
    "outage" {
        Recipe stop llm
        Recipe run --rm --no-deps qualify python /agent-recipe/qualify.py outage
    }
    "stop" { Recipe stop }
}
