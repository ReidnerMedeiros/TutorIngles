"""Configuracao central. Tudo pode ser trocado por variavel de ambiente."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
MODELS_DIR = ROOT / "models"
LOG_DIR = ROOT / "logs"
STATIC_DIR = ROOT / "static"

VOCAB_FILE = DATA_DIR / "vocabulary.txt"

# Pesos base do YOLO-World (baixados uma vez, com internet, pelo prepare_offline.py)
BASE_WEIGHTS = os.getenv("YW_BASE", "yolov8s-worldv2.pt")
# Modelo ja salvo com o vocabulario fixado (e o que roda no evento, offline)
VOCAB_MODEL = Path(os.getenv("YW_MODEL", str(MODELS_DIR / "vocab_world.pt")))

DET_CONF = float(os.getenv("DET_CONF", "0.30"))
DET_IMGSZ = int(os.getenv("DET_IMGSZ", "640"))

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:0.6b")
SLM_TIMEOUT = float(os.getenv("SLM_TIMEOUT", "25"))
SLM_ATTEMPTS = int(os.getenv("SLM_ATTEMPTS", "2"))
