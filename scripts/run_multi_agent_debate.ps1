# Simple launcher for the AIRU multi-agent debate prototype.
$ErrorActionPreference = "Stop"

$baseDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonExe = Join-Path $baseDir ".venv\Scripts\python.exe"
$scriptPath = Join-Path $baseDir "multi_agent_debate.py"

if (-not (Test-Path $pythonExe)) {
    Write-Error "Missing Python executable: $pythonExe"
}

if (-not (Test-Path $scriptPath)) {
    Write-Error "Missing script file: $scriptPath"
}

Set-Location $baseDir

Write-Host "[INFO] Starting AIRU debate prototype..."
Write-Host "[INFO] Working directory: $baseDir"

& $pythonExe $scriptPath
$exitCode = $LASTEXITCODE

if ($exitCode -ne 0) {
    Write-Error "Debate run failed. Exit code: $exitCode"
}

Write-Host "[INFO] Done. Check eval_results_prototype.json"
