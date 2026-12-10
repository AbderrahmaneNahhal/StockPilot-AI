param(
    [Parameter(Mandatory=$true)][ValidateSet('classic','ppocr','paddle-vl','qwen-vl')][string]$Stage,
    [ValidateSet('v1','v2')][string]$Corpus = 'v2',
    [ValidateSet('train','test')][string]$Split = 'test',
    [ValidateSet('cpu','cuda')][string]$Device = 'cpu',
    [switch]$TableOnly,
    [string[]]$Ids = @(),
    [int]$Timeout = 75,
    [string]$Name = '',
    [switch]$Smoke,
    [switch]$CachedCudaRuntime
)
$ErrorActionPreference = 'Stop'
$Repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$Scripts = (Resolve-Path $PSScriptRoot).Path
$Code = (Resolve-Path (Join-Path $Repo 'ai_lab/document_experiments')).Path
$Config = (Resolve-Path (Join-Path $Repo 'ai_lab/configs/phase_2a_2')).Path
$Dataset = (Resolve-Path (Join-Path $Repo "ai_lab/datasets/synthetic/documents-$Corpus")).Path
$Assets = Join-Path $Repo 'ai_lab/models/phase_2a_2'
$Result = (New-Item -ItemType Directory -Force (Join-Path $Repo 'ai_lab/results/phase_2a_2')).FullName
if ($Device -eq 'cuda' -and $Stage -notin @('paddle-vl','qwen-vl')) { throw 'Profil CUDA réservé aux deux VLM.' }
if ($CachedCudaRuntime -and $Device -ne 'cuda') { throw 'Image CUDA réservée au profil GPU.' }
if (!$Name) { $Name = "$Stage-$Corpus-$Split-$Device" }
if ($Name -notmatch '^[a-z0-9][a-z0-9_-]+$') { throw 'Nom de campagne invalide.' }
$Vlm = $Stage -in @('paddle-vl','qwen-vl')
$Threads = if ($Stage -eq 'ppocr') { 2 } else { 4 }
$Memory = if ($Vlm) { '3712m' } else { '2048m' }
$ArgsRun = @('run','--rm','--network','none','--cpus',"$Threads",'--memory',$Memory,'--pids-limit','128',
    '--label','com.docker.compose.project=stockpilot-lab-e1b','--label','com.docker.compose.service=benchmark',
    '-e','PYTHONPATH=/app','-e',"OMP_THREAD_LIMIT=$Threads",'-e','PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True',
    '--mount',"type=bind,source=$Scripts,target=/lab/scripts,readonly",'--mount',"type=bind,source=$Code,target=/app/ai_lab/document_experiments,readonly",
    '--mount',"type=bind,source=$Config,target=/config,readonly",'--mount',"type=bind,source=$Dataset,target=/corpus,readonly",
    '--mount',"type=bind,source=$Result,target=/results")
$ArgsBench = @('python','/lab/scripts/benchmark_documents_v2.py','/corpus/manifest.json','--output',"/results/$Name",'--split',$Split,
    '--stage',$Stage,'--threads',"$Threads",'--timeout',"$Timeout",'--protocol','/config/protocol.json')
if ($Stage -ne 'classic') {
    $Model = (Resolve-Path (Join-Path $Assets $Stage)).Path
    $ArgsRun += @('--mount',"type=bind,source=$Model,target=/models,readonly")
    $ArgsBench += @('--model-path','/models')
}
if ($Vlm) {
    if ($CachedCudaRuntime) {
        $RuntimePath = '/opt/llama/llama-b13070'
    } else {
        $RuntimeDir = if ($Device -eq 'cuda') { 'llama-cuda' } else { 'llama-cpp' }
        $Runtime = (Resolve-Path (Join-Path $Assets $RuntimeDir)).Path
        $Archive = if ($Device -eq 'cuda') { 'llama-b13070-bin-ubuntu-cuda-12.8-x64.tar.gz' } else { 'llama-b13070-bin-ubuntu-x64.tar.gz' }
        $ArgsRun += @('--mount',"type=bind,source=$Runtime,target=/runtime,readonly")
        $RuntimePath = "/runtime/$Archive"
    }
    $ArgsBench += @('--llama-runtime',$RuntimePath)
    if ($Device -eq 'cuda') {
        $CudaCache = (New-Item -ItemType Directory -Force (Join-Path $Assets 'cuda-cache')).FullName
        $ArgsRun += @('--gpus','all','-e','CUDA_CACHE_PATH=/cuda-cache','--mount',"type=bind,source=$CudaCache,target=/cuda-cache")
        $ArgsBench += @('--gpu-layers','99')
    }
    if ($TableOnly) { $ArgsBench += '--table-only' }
}
if ($Ids.Count) { $ArgsBench += '--ids'; $ArgsBench += $Ids }
$Image = if ($Stage -eq 'ppocr') { 'stockpilot-lab-ppocr:2a2' } elseif ($CachedCudaRuntime) { 'stockpilot-lab-cuda:2a2' } else { 'stockpilot-documents-demo-document-worker' }
if ($Smoke) {
    if ($Stage -eq 'classic' -or $Corpus -ne 'v1' -or $Split -ne 'train') {
        throw 'Les smoke tests utilisent des modèles et des pièces de développement de documents-v1.'
    }
    if ($Stage -eq 'ppocr') {
        $ArgsBench = @('python','/lab/scripts/smoke_ppocr.py','/corpus/fictif-dev-ar-scan.pdf','/models')
    } else {
        $Fixture = if ($Stage -eq 'paddle-vl') { 'fictif-dev-ar-scan.pdf' } else { 'fictif-dev-fr-scan.pdf' }
        $ArgsBench = @('python','/lab/scripts/smoke_document_vlm.py',$Stage,"/corpus/$Fixture",'/models',$RuntimePath)
        if ($Device -eq 'cuda') { $ArgsBench += @('--gpu-layers','99') }
        if ($TableOnly) { $ArgsBench += '--table-only' }
    }
    $Response = docker @ArgsRun $Image @ArgsBench
    $RunExit = $LASTEXITCODE
    if ($RunExit -ne 0) { exit $RunExit }
    if (!$Response) { throw 'Le smoke test a terminé sans résultat.' }
    $Response | Set-Content -Encoding UTF8 (Join-Path $Result "$Name-smoke.json")
    exit 0
} else {
    docker @ArgsRun $Image @ArgsBench
}
exit $LASTEXITCODE
