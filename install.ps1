# «Сигнал» — первый запуск (Windows).
# Запускать через install.bat либо: powershell -ExecutionPolicy Bypass -File install.ps1
$ErrorActionPreference = "Stop"
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
$MovingWeights = Join-Path $Root "backend\weights\yolo11n.pt"
$SegmentWeights = Join-Path $Root "task-source\Хакатон\best_segment.pt"
$MovingUrl = "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt"

function Step($msg) { Write-Host ""; Write-Host "==> $msg" -ForegroundColor Cyan }
function Fail($msg) { Write-Host "ОШИБКА: $msg" -ForegroundColor Red; exit 1 }

Write-Host "Установка «Сигнала» в $Root"

# --- 1. Python ---
Step "Проверка Python 3"
$python = $null
if (Get-Command python -ErrorAction SilentlyContinue) { $python = "python" }
elseif (Get-Command py -ErrorAction SilentlyContinue) { $python = "py" }
else { Fail "python не найден. Установите Python 3.12+ с python.org (отметьте 'Add to PATH')." }
$version = & $python --version 2>&1
if ("$version" -notmatch "Python 3") {
    Fail "нужен Python 3 (3.12+). Найдено: $version. Если это заглушка Microsoft Store — установите настоящий Python с python.org."
}
Write-Host $version

# --- 2. Виртуальное окружение и зависимости ---
Step "Виртуальное окружение и зависимости backend"
if (-not (Test-Path $VenvPython)) {
    & $python -m venv .venv
    if ($LASTEXITCODE -ne 0) { Fail "не удалось создать .venv" }
}
& $VenvPython -m pip install --quiet --upgrade pip
& $VenvPython -m pip install --quiet -r backend\requirements.txt
if ($LASTEXITCODE -ne 0) { Fail "не удалось установить зависимости backend\requirements.txt" }
Write-Host "Зависимости установлены."

# --- 3. Веса модели движущихся объектов (COCO) ---
Step "Веса yolo11n.pt (движущиеся объекты, ~5 МБ)"
New-Item -ItemType Directory -Force -Path (Join-Path $Root "backend\weights") | Out-Null
if (Test-Path $MovingWeights) {
    Write-Host "Уже на месте: $MovingWeights"
} else {
    $tmp = "$MovingWeights.part"
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $MovingUrl -OutFile $tmp -UseBasicParsing
        Move-Item $tmp $MovingWeights -Force
        Write-Host "Скачано: $MovingWeights"
    } catch {
        if (Test-Path $tmp) { Remove-Item $tmp -Force }
        Write-Host "ОШИБКА: не удалось скачать $MovingUrl" -ForegroundColor Red
        Write-Host "Скачайте файл вручную и положите в backend\weights\"
        exit 1
    }
}

# --- 4. Веса сегментации светофоров ---
# Файл 125 МБ не входит в репозиторий (лимит GitHub) — берётся из
# материалов хакатона, которые нужно положить рядом с проектом.
Step "Проверка весов сегментации светофоров"
if (Test-Path $SegmentWeights) {
    Write-Host "Найдены: $SegmentWeights"
} else {
    Write-Host "ОШИБКА: не найден файл task-source\Хакатон\best_segment.pt" -ForegroundColor Red
    Write-Host ""
    Write-Host "Весы best_segment.pt (125 МБ) идут в материалах хакатона"
    Write-Host "и не включены в репозиторий (GitHub не принимает файлы >100 МБ)."
    Write-Host "Скопируйте папку task-source\ из материалов в каталог проекта:"
    Write-Host "    project_dir\task-source\Хакатон\best_segment.pt"
    Write-Host "Подробности: README_PROJECT.md, раздел «Установка и запуск»."
    exit 1
}

# --- 5. Frontend ---
Step "Проверка сборки frontend"
if (Test-Path (Join-Path $Root "backend\static\index.html")) {
    Write-Host "Сборка уже в репозитории (backend\static) — пересборка не нужна."
} else {
    if (Get-Command bun -ErrorAction SilentlyContinue) {
        Push-Location frontend; bun install; bun run build; Pop-Location
    } elseif (Get-Command npm -ErrorAction SilentlyContinue) {
        Push-Location frontend; npm install; npm run build; Pop-Location
    } else {
        Write-Host "ВНИМАНИЕ: нет bun/npm, а собранного frontend нет (backend\static)." -ForegroundColor Red
        Write-Host "Установите bun (https://bun.sh) или Node.js и повторите установку."
        exit 1
    }
}

# --- 6. Проверка импорта ---
Step "Проверка установки"
$check = @"
import sys
sys.path.insert(0, 'backend')
import fastapi, cv2, yaml, ultralytics  # noqa: F401
from app import db
from app.cv.config import PairConfig
from app.settings import DEMO_VIDEOS, ROOT
cfg = PairConfig.from_yaml()
weights = ROOT / cfg.segment_weights
assert weights.is_file(), f'веса не найдены: {weights}'
print('Импорт модулей: OK')
print('Веса сегментации:', weights)
print('Демо-камеры с записями:', ', '.join(DEMO_VIDEOS) or 'нет (task-source неполный)')
"@
$check | & $VenvPython -
if ($LASTEXITCODE -ne 0) { Fail "контрольный импорт модулей не прошёл" }

Write-Host ""
Write-Host "Установка завершена. Запуск:  .\start.bat" -ForegroundColor Green
