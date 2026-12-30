<#
.SYNOPSIS
    Start TwinForgeAI server in single-worker backend mode or standalone mock mode.
#>
param(
    [switch]$Mock,
    [string]$HostAddress = $(if ($env:TWINFORGE_HOST) { $env:TWINFORGE_HOST } else { "127.0.0.1" }),
    [int]$Port = $(if ($env:TWINFORGE_PORT) { [int]$env:TWINFORGE_PORT } else { 8000 })
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RootDir = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RootDir

$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
$PythonBin = if (Test-Path $VenvPython) { $VenvPython } else { "python" }
$BackendEntry = Join-Path $RootDir "Backend\backend\app\main.py"

if ($Mock -or -not (Test-Path $BackendEntry) -or ((Get-Item $BackendEntry).Length -eq 0)) {
    if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
        Write-Error "Node.js is required to run mock\mock_server.js."
    }
    Write-Host "Starting TwinForgeAI standalone mock server on http://${HostAddress}:${Port}"
    $env:MOCK_HOST = $HostAddress
    $env:MOCK_PORT = "$Port"
    & node (Join-Path $RootDir "mock\mock_server.js")
    exit $LASTEXITCODE
}

$env:PYTHONPATH = "${RootDir}\Backend;${RootDir}\src;${env:PYTHONPATH}"
Write-Host "Starting TwinForgeAI backend (single worker) on http://${HostAddress}:${Port}"
& $PythonBin -m uvicorn backend.app.main:app --app-dir Backend --host $HostAddress --port $Port --workers 1
exit $LASTEXITCODE
