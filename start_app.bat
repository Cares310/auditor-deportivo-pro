@echo off
title Auditor Deportivo Pro (SofaScore IA + TriunfoBet)
cd /d "%~dp0"
if exist "backend\.venv\Scripts\python.exe" (
    "backend\.venv\Scripts\python.exe" start_desktop.py
) else (
    echo [ERROR] No se encontro el entorno virtual en backend\.venv
    echo Ejecuta primero: cd backend ^&^& python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
    pause
)
