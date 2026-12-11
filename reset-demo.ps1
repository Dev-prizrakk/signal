param(
    [string]$Python = "$PSScriptRoot/.venv/Scripts/python.exe"
)

$ErrorActionPreference = "Stop"
$Python = (Get-Command $Python -CommandType Application).Source
$storage = Join-Path $PSScriptRoot "storage"
if (Test-Path -LiteralPath $storage) {
    $backup = Join-Path $PSScriptRoot ("storage-backup-" + (Get-Date -Format "yyyyMMdd-HHmmss-fff"))
    if (Test-Path -LiteralPath $backup) { throw "Backup already exists: $backup" }
    Move-Item -LiteralPath $storage -Destination $backup
    Write-Output "Storage backed up to $backup"
}

Push-Location (Join-Path $PSScriptRoot "backend")
try {
    & $Python -B -c "from app import db, seed; from app.settings import INBOX_DIR; db.init_db(); seed.seed(); INBOX_DIR.mkdir(parents=True, exist_ok=True)"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Output "Clean demo storage initialized"
} finally {
    Pop-Location
}
