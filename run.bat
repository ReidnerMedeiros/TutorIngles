@echo off
rem Inicia o professor de ingles por imagem (Windows).
rem Primeira vez: crie o ambiente e instale com "setup.bat", depois "python scripts\prepare_offline.py" (com internet).
if not exist .venv\Scripts\activate.bat (
  echo Ambiente nao encontrado. Rode setup.bat primeiro.
  exit /b 1
)
call .venv\Scripts\activate.bat
echo Abra http://127.0.0.1:8000 no navegador.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
