@echo off
rem Inicia o sistema em HTTPS para o celular Android (Windows).
chcp 65001 >nul
if not exist .venv\Scripts\activate.bat (
  echo Ambiente nao encontrado. Rode setup.bat primeiro.
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
python scripts\run_mobile.py %*
pause
