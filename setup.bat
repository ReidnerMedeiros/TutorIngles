@echo off
rem Cria o ambiente virtual e instala as dependencias (precisa de internet).
python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Pronto. Proximos passos (com internet):
echo   1. ollama pull qwen3:0.6b
echo   2. python scripts\prepare_offline.py
echo   3. run.bat
