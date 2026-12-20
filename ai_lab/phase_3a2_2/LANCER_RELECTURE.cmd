@echo off
setlocal
set "STOCKPILOT_PYTHON=%~dp0..\..\backend\.venv\Scripts\python.exe"
if not exist "%STOCKPILOT_PYTHON%" (
    echo Environnement Python local introuvable. Utilisez Python 3.11 avec review_selection.py.
    pause
    exit /b 1
)
set "PYTHONDONTWRITEBYTECODE=1"
"%STOCKPILOT_PYTHON%" "%~dp0review_selection.py"
if errorlevel 1 pause
