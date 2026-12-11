# «Сигнал» — запуск сервера (Windows).
# Запускать через start.bat либо: powershell -ExecutionPolicy Bypass -File start.ps1 [-Port 8002]
param(
    [int]$Port = 8002,
    [string]$HostName = "127.0.0.1"
)
$ErrorActionPreference = "Stop"
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
$MovingWeights = Join-Path $Root "backend\weights\yolo11n.pt"
$SegmentWeights = Join-Path $Root "task-source\Хакатон\best_segment.pt"

if (-not (Test-Path $VenvPython)) {
    Write-Host "ОШИБКА: окружение не создано. Сначала выполните:  .\install.bat" -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $SegmentWeights)) {
    Write-Host "ОШИБКА: нет task-source\Хакатон\best_segment.pt — положите материалы хакатона в task-source\" -ForegroundColor Red
    Write-Host "(см. README_PROJECT.md, раздел «Установка и запуск»)"
    exit 1
}
if (-not (Test-Path $MovingWeights)) {
    Write-Host "ОШИБКА: нет backend\weights\yolo11n.pt — выполните:  .\install.bat" -ForegroundColor Red
    exit 1
}

Write-Host "«Сигнал» запускается на http://${HostName}:$Port (остановка: Ctrl+C)"
& $VenvPython backend\run.py --port $Port --host $HostName
