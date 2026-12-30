@echo off
rem Avvia l'interfaccia di remunerator.py. Tieni remunerator.py e index.html nella stessa cartella.
title remunerator
cd /d "%~dp0"
if not exist remunerator.py (
  echo Manca remunerator.py: mettilo nella stessa cartella di questo file.
  pause
  exit /b 1
)
where py >nul 2>nul
if not errorlevel 1 (
  py -3 remunerator.py apri
) else (
  python remunerator.py apri
)
if errorlevel 1 (
  echo.
  echo Il programma non si e' avviato. Se Python non e' installato, scaricalo da python.org
  pause
)
