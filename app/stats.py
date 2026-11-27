"""Registro de uso: um CSV em disco e contadores na memoria.

Os numeros daqui alimentam a secao de Resultados do banner.
"""
from __future__ import annotations

import csv
import threading
import time
from collections import Counter
from pathlib import Path

from .config import LOG_DIR

FIELDS = ["momento", "palavra", "nivel", "fonte", "motivo_da_1a_falha", "slm_ms"]


class Stats:
    def __init__(self, log_dir: Path = LOG_DIR):
        self.path = log_dir / "uso.csv"
        log_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.lessons = 0
        self.by_source: Counter = Counter()
        self.by_level: Counter = Counter()
        self.reasons: Counter = Counter()
        self.words: Counter = Counter()
        self._slm_ms_total = 0
        self.detect_calls = 0
        self._detect_ms_total = 0
        if not self.path.exists():
            with self.path.open("w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(FIELDS)

    def add_detect(self, ms: int) -> None:
        with self._lock:
            self.detect_calls += 1
            self._detect_ms_total += ms

    def add_lesson(self, lesson: dict) -> None:
        first_fail = next((a["reason"] for a in lesson["attempts"] if not a["ok"]), "")
        with self._lock:
            self.lessons += 1
            self.by_source[lesson["source"]] += 1
            self.by_level[lesson["level"]] += 1
            self.words[lesson["word"]] += 1
            if first_fail:
                self.reasons[first_fail.split("_")[0] if first_fail.startswith("tamanho") else first_fail] += 1
            self._slm_ms_total += lesson["slm_ms"]
            with self.path.open("a", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(
                    [time.strftime("%Y-%m-%d %H:%M:%S"), lesson["word"], lesson["level"], lesson["source"], first_fail, lesson["slm_ms"]]
                )

    def summary(self) -> dict:
        with self._lock:
            n = self.lessons
            return {
                "aulas": n,
                "frases_do_slm_aprovadas": self.by_source.get("slm", 0),
                "frases_de_reserva": self.by_source.get("fallback", 0),
                "taxa_slm_aprovado": round(self.by_source.get("slm", 0) / n, 3) if n else None,
                "tempo_medio_slm_ms": round(self._slm_ms_total / n) if n else None,
                "tempo_medio_deteccao_ms": round(self._detect_ms_total / self.detect_calls) if self.detect_calls else None,
                "deteccoes": self.detect_calls,
                "por_nivel": dict(self.by_level),
                "motivos_de_falha": dict(self.reasons),
                "palavras_mais_vistas": self.words.most_common(10),
            }
