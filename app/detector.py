"""Detector YOLO-World com vocabulario fixo, carregado do disco (offline)."""
from __future__ import annotations

import io
import threading
from dataclasses import dataclass

from .config import DET_CONF, DET_IMGSZ, VOCAB_MODEL
from .vocab import Entry, Vocabulary


@dataclass
class Detection:
    entry: Entry
    conf: float
    box: tuple[float, float, float, float]  # x1,y1,x2,y2 normalizados (0 a 1)

    def to_dict(self) -> dict:
        e = self.entry
        return {
            "word": e.word,
            "pt": e.pt,
            "category": e.category,
            "conf": round(self.conf, 3),
            "box": [round(v, 4) for v in self.box],
        }


def iou(a, b) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def clean(dets: list[Detection], categories: set[str] | None) -> list[Detection]:
    """Aplica a logica do projeto sobre o que o YOLO devolveu.

    1. Uma deteccao de aula some se uma classe isca (mao, celular...) cobre a mesma area
       com confianca maior ou igual.
    2. Classes isca nunca viram aula.
    3. O filtro de categorias (pedido do visitante interpretado pelo SLM) e aplicado aqui.
    """
    baits = [d for d in dets if not d.entry.lesson]
    keep: list[Detection] = []
    for d in dets:
        if not d.entry.lesson:
            continue
        if any(b.conf >= d.conf and iou(b.box, d.box) > 0.5 for b in baits):
            continue
        if categories is not None and d.entry.category not in categories:
            continue
        keep.append(d)
    return sorted(keep, key=lambda d: d.conf, reverse=True)


class Detector:
    def __init__(self, vocab: Vocabulary, model_path=VOCAB_MODEL):
        from ultralytics import YOLO  # importado aqui para os testes nao exigirem o pacote

        if not model_path.exists():
            raise FileNotFoundError(
                f"Modelo nao encontrado em {model_path}. Rode: python scripts/prepare_offline.py"
            )
        self.vocab = vocab
        self.model = YOLO(str(model_path))
        raw_names = self.model.names
        names = set(raw_names.values() if isinstance(raw_names, dict) else raw_names)
        missing = [p for p in vocab.prompts if p not in names]
        if missing:
            raise RuntimeError(
                "O modelo salvo nao bate com data/vocabulary.txt "
                f"(faltam {len(missing)} itens, ex.: {missing[:3]}). "
                "Rode de novo: python scripts/prepare_offline.py"
            )
        self._lock = threading.Lock()

    def raw(self, image_bytes: bytes, conf: float = DET_CONF) -> list[Detection]:
        from PIL import Image

        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        w, h = img.size
        with self._lock:
            result = self.model.predict(img, conf=conf, imgsz=DET_IMGSZ, verbose=False, max_det=30)[0]
        out: list[Detection] = []
        names = result.names
        for xyxy, c, k in zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist(), result.boxes.cls.tolist()):
            entry = self.vocab.by_prompt.get(names[int(k)])
            if entry is None:
                continue
            x1, y1, x2, y2 = xyxy
            out.append(Detection(entry, float(c), (x1 / w, y1 / h, x2 / w, y2 / h)))
        return out

    def detect(self, image_bytes: bytes, conf: float = DET_CONF, categories: set[str] | None = None) -> list[Detection]:
        return clean(self.raw(image_bytes, conf), categories)
