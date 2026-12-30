@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".env" (
    echo [!] Copy .env.example to .env and set BOT_TOKEN, WEBAPP_URL, MINIAPP_LINK first.
    pause
    exit /b 1
)

set "PY_CMD=python"
if exist "%LOCALAPPDATA%\Programs\Python\Python39\python.exe" (
    set "PY_CMD=%LOCALAPPDATA%\Programs\Python\Python39\python.exe"
)

"%PY_CMD%" bot.py
pause
