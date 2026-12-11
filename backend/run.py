"""Запуск backend «Сигнала».

Всегда один воркер: CV-движок сериализуется замком, а реестр заданий
живёт в памяти процесса.
"""
import argparse

import uvicorn

from app.main import app


def main() -> None:
    parser = argparse.ArgumentParser(description="Сигнал — backend")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, workers=1)


if __name__ == "__main__":
    main()
