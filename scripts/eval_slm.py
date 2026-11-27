"""Ensaio do SLM: gera frases para varias palavras e mede quantas passam na validacao.

Uso:
    python scripts/eval_slm.py            # 30 palavras sorteadas, os dois niveis
    python scripts/eval_slm.py 50         # 50 palavras

Saidas:
- taxa de frases aprovadas na 1a tentativa (sem usar a frase de reserva) e tempo medio;
- logs/avaliacao_slm.csv com todas as frases. Preencha a coluna "correta_manual" (s/n)
  lendo as frases: a validacao automatica nao pega erro de gramatica.
"""
import csv
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import lesson, slm, vocab  # noqa: E402
from app.config import LOG_DIR, OLLAMA_MODEL  # noqa: E402


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    ok, msg = slm.available()
    if not ok:
        print(msg)
        return 1
    entries = vocab.load().lesson_entries()
    random.seed(7)
    sample = random.sample(entries, min(n, len(entries)))

    rows, first_ok, total, times = [], 0, 0, []
    reasons: dict[str, int] = {}
    for e in sample:
        for level in lesson.LEVELS:
            system, user = lesson.build_prompt(e, level)
            t0 = time.perf_counter()
            try:
                data = slm.chat_json(system, user, lesson.SCHEMA)
                sentence = lesson._normalize(str(data.get("sentence", "")))
            except Exception as exc:  # noqa: BLE001
                sentence = ""
                reason, valid = f"erro_{exc.__class__.__name__}", False
            else:
                valid, reason = lesson.validate(sentence, e, level)
            ms = (time.perf_counter() - t0) * 1000
            times.append(ms)
            total += 1
            first_ok += valid
            if not valid:
                key = reason.split("_")[0] if reason.startswith("tamanho") else reason
                reasons[key] = reasons.get(key, 0) + 1
            rows.append([e.word, level, sentence, "sim" if valid else "nao", reason, f"{ms:.0f}", ""])
            print(f"[{level[:5]}] {e.word:<14} {'ok  ' if valid else 'FALHA'} {sentence}")

    LOG_DIR.mkdir(exist_ok=True)
    out = LOG_DIR / "avaliacao_slm.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["palavra", "nivel", "frase", "passou_validacao", "motivo", "ms", "correta_manual"])
        w.writerows(rows)

    print(f"\nModelo: {OLLAMA_MODEL}")
    print(f"Aprovadas na 1a tentativa: {first_ok}/{total} ({100 * first_ok / total:.0f}%)")
    print(f"Tempo medio por frase: {statistics.mean(times):.0f} ms")
    if reasons:
        print("Motivos de falha:", reasons)
    print(f"Arquivo para conferencia manual: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
