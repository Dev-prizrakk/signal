#!/usr/bin/env bash
# «Сигнал» — запуск сервера.
#
# Использование:  ./start.sh [порт] [хост]
# По умолчанию:    127.0.0.1:8002
#
# Остановка: Ctrl+C.
# Фоновый запуск:  nohup ./start.sh > signal.log 2>&1 &
set -euo pipefail
cd "$(dirname "$0")"

PORT="${1:-8002}"
HOST="${2:-127.0.0.1}"
VENV=".venv"
SEGMENT_WEIGHTS="task-source/Хакатон/best_segment.pt"
MOVING_WEIGHTS="backend/weights/yolo11n.pt"

# --- Проверки ---
if [ ! -x "$VENV/bin/python" ]; then
    echo "ОШИБКА: окружение не создано. Сначала выполните:  ./install.sh"
    exit 1
fi
if [ ! -f "$SEGMENT_WEIGHTS" ]; then
    echo "ОШИБКА: нет $SEGMENT_WEIGHTS — положите материалы хакатона в task-source/"
    echo "(см. README_PROJECT.md, раздел «Установка и запуск»)"
    exit 1
fi
if [ ! -f "$MOVING_WEIGHTS" ]; then
    echo "ОШИБКА: нет $MOVING_WEIGHTS — выполните:  ./install.sh"
    exit 1
fi

# База данных и демо-камеры создаются автоматически при первом старте.
echo "«Сигнал» запускается на http://$HOST:$PORT (остановка: Ctrl+C)"
mkdir -p storage
exec "$VENV/bin/python" backend/run.py --port "$PORT" --host "$HOST"
