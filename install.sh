#!/usr/bin/env bash
# «Сигнал» — первый запуск.
# Создаёт окружение, ставит зависимости, скачивает веса yolo11n.pt
# и проверяет исходные материалы хакатона в task-source/.
#
# Использование:  ./install.sh
set -euo pipefail
cd "$(dirname "$0")"

# Пути
VENV=".venv"
WEIGHTS_DIR="backend/weights"
MOVING_WEIGHTS="$WEIGHTS_DIR/yolo11n.pt"
SEGMENT_WEIGHTS="task-source/Хакатон/best_segment.pt"
MOVING_URL="https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt"

step() { echo; echo "==> $1"; }

echo "Установка «Сигнала» в $(pwd)"

# --- 1. Python ---
step "Проверка Python 3"
command -v python3 >/dev/null || { echo "ОШИБКА: python3 не найден."; exit 1; }
python3 --version

# --- 2. Виртуальное окружение и зависимости ---
step "Виртуальное окружение и зависимости backend"
if [ ! -d "$VENV" ]; then
    python3 -m venv "$VENV"
fi
"$VENV/bin/pip" install --quiet --upgrade pip
"$VENV/bin/pip" install --quiet -r backend/requirements.txt
echo "Зависимости установлены."

# --- 3. Веса модели движущихся объектов (COCO) ---
step "Веса yolo11n.pt (движущиеся объекты, ~5 МБ)"
mkdir -p "$WEIGHTS_DIR"
if [ -f "$MOVING_WEIGHTS" ]; then
    echo "Уже на месте: $MOVING_WEIGHTS"
else
    if curl -fsSL -o "$MOVING_WEIGHTS.part" "$MOVING_URL"; then
        mv "$MOVING_WEIGHTS.part" "$MOVING_WEIGHTS"
        echo "Скачано: $MOVING_WEIGHTS"
    else
        rm -f "$MOVING_WEIGHTS.part"
        echo "ОШИБКА: не удалось скачать $MOVING_URL"
        echo "Скачайте файл вручную и положите в $WEIGHTS_DIR/"
        exit 1
    fi
fi

# --- 4. Веса сегментации светофоров ---
# Файл 125 МБ не входит в репозиторий (лимит GitHub) — берётся из
# материалов хакатона, которые нужно положить рядом с проектом.
step "Проверка весов сегментации светофоров"
if [ -f "$SEGMENT_WEIGHTS" ]; then
    echo "Найдены: $SEGMENT_WEIGHTS"
else
    echo "ОШИБКА: не найден файл $SEGMENT_WEIGHTS"
    echo
    echo "Весы best_segment.pt (125 МБ) идут в материалах хакатона"
    echo "и не включены в репозиторий (GitHub не принимает файлы >100 МБ)."
    echo "Скопируйте папку task-source/ из материалов в каталог проекта:"
    echo "    project_dir/task-source/Хакатон/best_segment.pt"
    echo "Подробности: README_PROJECT.md, раздел «Установка и запуск»."
    exit 1
fi

# --- 5. Frontend ---
step "Проверка сборки frontend"
if [ -f backend/static/index.html ]; then
    echo "Сборка уже в репозитории (backend/static) — пересборка не нужна."
else
    if command -v bun >/dev/null; then
        (cd frontend && bun install && bun run build)
    elif command -v npm >/dev/null; then
        (cd frontend && npm install && npm run build)
    else
        echo "ВНИМАНИЕ: нет bun/npm, а собранного frontend нет (backend/static)."
        echo "Установите bun (https://bun.sh) или Node.js и повторите ./install.sh"
        exit 1
    fi
fi

# --- 6. Проверка импорта ---
step "Проверка установки"
"$VENV/bin/python" - <<'EOF'
import sys
sys.path.insert(0, "backend")
import fastapi, cv2, yaml, ultralytics  # noqa: F401
from app import db
from app.cv.config import PairConfig
from app.settings import DEMO_VIDEOS, ROOT
cfg = PairConfig.from_yaml()
weights = ROOT / cfg.segment_weights
assert weights.is_file(), f"веса не найдены: {weights}"
print("Импорт модулей: OK")
print("Веса сегментации:", weights)
print("Демо-камеры с записями:", ", ".join(DEMO_VIDEOS) or "нет (task-source неполный)")
EOF

echo
echo "Установка завершена. Запуск:   ./start.sh"
