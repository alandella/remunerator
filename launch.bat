@echo off
rem Avvia l'interfaccia di remunerator. Tieni questo file accanto a index.html e alla cartella remunerator.
setlocal
title remunerator
cd /d "%~dp0"
if not exist remunerator\cli.py (
  echo Manca la cartella remunerator: deve stare accanto a questo file.
  pause
  exit /b 1
)
set "PY=python"
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
%PY% -m remunerator apri
if errorlevel 1 (
  echo.
  echo Il programma non si e' avviato. Se Python non e' installato, scaricalo da python.org
  pause
)
