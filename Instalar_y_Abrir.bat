@echo off
title Auditor Deportivo Pro — Instalacion y Arranque Automatico
cd /d "%~dp0"

echo ============================================================
echo   Auditor Deportivo Pro (SofaScore IA + TriunfoBet)
echo   Instalacion y arranque automatico
echo ============================================================

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] No se encontro Python 3 instalado en el sistema.
    echo Descargalo desde https://www.python.org/downloads/ y marca "Add Python to PATH".
    echo O usa directamente el ejecutable portable AuditorDeportivoPro.exe desde Releases.
    pause
    exit /b 1
)

if not exist "backend\.venv\Scripts\python.exe" (
    echo [1/4] Creando entorno virtual Python...
    python -m venv "backend\.venv"
    if errorlevel 1 (
        echo [ERROR] Fallo la creacion del entorno virtual.
        pause
        exit /b 1
    )
)

echo [2/4] Verificando dependencias de Python...
"backend\.venv\Scripts\python.exe" -m pip install --upgrade pip -q
"backend\.venv\Scripts\pip.exe" install -r "backend\requirements.txt" -q

if not exist "frontend\dist\index.html" (
    where npm >nul 2>&1
    if errorlevel 1 (
        echo [AVISO] frontend\dist no existe y Node.js/npm no esta instalado.
        echo Instala Node.js desde https://nodejs.org/ o usa el .exe portable de Releases.
        pause
        exit /b 1
    )
    echo [3/4] Compilando interfaz web React...
    pushd "frontend"
    call npm install --no-audit --no-fund
    call npm run build
    popd
)

echo [4/4] Iniciando Auditor Deportivo Pro...
"backend\.venv\Scripts\python.exe" start_desktop.py
