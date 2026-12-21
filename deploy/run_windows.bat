@echo off
setlocal enabledelayedexpansion

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%.."

if not defined TWINFORGE_HOST set "TWINFORGE_HOST=127.0.0.1"
if not defined TWINFORGE_PORT set "TWINFORGE_PORT=8000"
set "MODE=%~1"

if exist ".venv\Scripts\activate.bat" (
    call ".venv\Scripts\activate.bat"
)

if /I "%MODE%"=="--mock" goto :run_mock
if not exist "Backend\backend\app\main.py" goto :run_mock

set "PYTHONPATH=%CD%\Backend;%CD%\src;%PYTHONPATH%"
echo Starting TwinForgeAI backend (single worker) on http://%TWINFORGE_HOST%:%TWINFORGE_PORT%
python -m uvicorn backend.app.main:app --app-dir Backend --host "%TWINFORGE_HOST%" --port "%TWINFORGE_PORT%" --workers 1
goto :eof

:run_mock
where node >nul 2>&1
if errorlevel 1 (
    echo Error: Node.js is required to run mock\mock_server.js.
    exit /b 1
)
echo Starting TwinForgeAI standalone mock server on http://%TWINFORGE_HOST%:%TWINFORGE_PORT%
set "MOCK_HOST=%TWINFORGE_HOST%"
set "MOCK_PORT=%TWINFORGE_PORT%"
node "mock\mock_server.js"
endlocal
