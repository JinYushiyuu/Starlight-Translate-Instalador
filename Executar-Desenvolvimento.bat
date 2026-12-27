@echo off
chcp 65001 >nul
title Executar Starlight Translate - Desenvolvimento
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
  echo Python nao encontrado. Instale em https://www.python.org/downloads/
  echo e marque a opcao "Add Python to PATH". Depois rode este arquivo de novo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  py -m venv .venv || goto erro
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto erro
) else (
  .venv\Scripts\python.exe -c "import PySide6, requests" >nul 2>nul
  if errorlevel 1 (
    .venv\Scripts\python.exe -m pip install -r requirements.txt || goto erro
  )
)

.venv\Scripts\python.exe main.py
if errorlevel 1 goto erro
exit /b 0

:erro
echo.
echo Nao foi possivel iniciar o instalador. Copie o texto acima para investigar o erro.
pause
exit /b 1
