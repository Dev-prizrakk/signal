@echo off
rem «Сигнал» — запуск сервера (обёртка вокруг start.ps1)
rem Использование:  start.bat [порт] [хост]     (по умолчанию 127.0.0.1:8002)
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
echo.
pause
