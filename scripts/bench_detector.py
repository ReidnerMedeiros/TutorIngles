"""Teste rapido do detector com fotos suas.

Coloque as imagens numa pasta com o nome começando pela palavra esperada:
    apple_1.jpg, apple_2.png, bottle_celular.jpg, hot dog_1.jpg ...
(o que vem antes do primeiro "_" e a palavra esperada; sem "_" vale o nome inteiro)

Uso:
    python scripts/bench_detector.py fotos/
Para simular o evento, tire as fotos filmando a tela do celular com a camera do notebook.
"""
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import vocab  # noqa: E402
from app.detector import Detector  # noqa: E402

EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    folder = Path(sys.argv[1])
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in EXT)
    if not files:
        print("Nenhuma imagem encontrada.")
        return 1
    v = vocab.load()
    det = Detector(v)
    det.detect(files[0].read_bytes())  # aquecimento, nao conta no tempo

    hits, times, rows = 0, [], []
    for p in files:
        expected = p.stem.split("_")[0].strip().lower()
        t0 = time.perf_counter()
        dets = det.detect(p.read_bytes())
        ms = (time.perf_counter() - t0) * 1000
        times.append(ms)
        top = dets[0] if dets else None
        got = top.entry.word if top else "(nada)"
        conf = f"{top.conf:.2f}" if top else "-"
        ok = got == expected
        hits += ok
        rows.append((p.name, expected, got, conf, "ok" if ok else "ERRO", f"{ms:.0f} ms"))

    w = max(len(r[0]) for r in rows)
    for r in rows:
        print(f"{r[0]:<{w}}  esperado={r[1]:<14} veio={r[2]:<14} conf={r[3]:<5} {r[4]:<4} {r[5]}")
    print(f"\nAcertos no 1o lugar: {hits}/{len(files)} ({100 * hits / len(files):.0f}%)")
    print(f"Tempo medio: {statistics.mean(times):.0f} ms por imagem (~{1000 / statistics.mean(times):.1f} quadros/s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
