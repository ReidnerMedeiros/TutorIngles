#!/usr/bin/env bash
# Inicia o professor de ingles por imagem (Linux/macOS).
set -e
cd "$(dirname "$0")"
[ -d .venv ] || { python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt; }
. .venv/bin/activate
echo "Abra http://127.0.0.1:8000 no navegador."
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
