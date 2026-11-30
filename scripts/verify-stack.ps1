param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173
)

$ErrorActionPreference = 'Stop'
$health = Invoke-RestMethod "http://127.0.0.1:$BackendPort/api/v1/health" -TimeoutSec 10
if ($health.status -ne 'ok' -or $health.service -ne 'stockpilot-api') {
    throw 'Health API invalide.'
}
$ready = Invoke-RestMethod "http://127.0.0.1:$BackendPort/api/v1/ready" -TimeoutSec 10
if ($ready.status -ne 'ready' -or $ready.database -ne 'up') {
    throw 'PostgreSQL non disponible.'
}
$frontend = Invoke-WebRequest "http://127.0.0.1:$FrontendPort" -UseBasicParsing -TimeoutSec 10
if ($frontend.StatusCode -ne 200 -or $frontend.Content -notmatch 'StockPilot') {
    throw 'Frontend non accessible.'
}
$proxied = Invoke-RestMethod "http://127.0.0.1:$FrontendPort/api/v1/health" -TimeoutSec 10
if ($proxied.status -ne 'ok' -or $proxied.service -ne 'stockpilot-api') {
    throw 'Proxy frontend vers backend invalide.'
}
$proxiedReady = Invoke-RestMethod "http://127.0.0.1:$FrontendPort/api/v1/ready" -TimeoutSec 10
if ($proxiedReady.status -ne 'ready' -or $proxiedReady.database -ne 'up') {
    throw 'Readiness via frontend invalide.'
}
$schema = Invoke-RestMethod "http://127.0.0.1:$BackendPort/openapi.json" -TimeoutSec 10
if (-not $schema.paths.'/api/v1/ready') { throw 'Schema OpenAPI incomplet.' }
Write-Output 'OK : frontend, API, proxy, PostgreSQL et OpenAPI repondent.'
