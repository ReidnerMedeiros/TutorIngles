"""Cliente do SLM local (Ollama). Toda saida e JSON preso a um schema."""
from __future__ import annotations

import json

import requests

from .config import OLLAMA_MODEL, OLLAMA_URL, SLM_TIMEOUT


def chat_json(system: str, user: str, schema: dict, timeout: float = SLM_TIMEOUT, temperature: float = 0.5) -> dict:
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
        "think": False,
        "format": schema,
        "keep_alive": "30m",
        "options": {"temperature": temperature, "num_predict": 120},
    }
    r = requests.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=timeout)
    r.raise_for_status()
    return json.loads(r.json()["message"]["content"])


def available() -> tuple[bool, str]:
    """Diz se o Ollama responde e se o modelo esta baixado."""
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        r.raise_for_status()
        names = [m.get("name", "") for m in r.json().get("models", [])]
    except Exception as exc:  # noqa: BLE001
        return False, f"Ollama nao respondeu ({exc.__class__.__name__})"
    if not any(n == OLLAMA_MODEL or n.startswith(OLLAMA_MODEL + ":") or OLLAMA_MODEL.startswith(n) for n in names):
        return False, f"Modelo {OLLAMA_MODEL} nao encontrado. Rode: ollama pull {OLLAMA_MODEL}"
    return True, "ok"
