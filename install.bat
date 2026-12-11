@echo off
rem «Сигнал» — первый запуск (обёртка вокруг install.ps1)
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
echo.
if errorlevel 1 (
    echo Установка НЕ завершена — см. сообщения выше.
) else (
    echo Всё готово. Запуск приложения:  start.bat
)
pause
