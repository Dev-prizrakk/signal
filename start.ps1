param(
    [int]$Port = 8002,
    [string]$BindAddress = "127.0.0.1",
    [string]$Python = "$PSScriptRoot/.venv/Scripts/python.exe"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force (Join-Path $PSScriptRoot "storage") | Out-Null
& $Python (Join-Path $PSScriptRoot "backend/run.py") --port $Port --host $BindAddress
exit $LASTEXITCODE
