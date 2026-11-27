"""Prepara tudo o que precisa de internet. Rode UMA vez, com internet, antes do evento.

1. Baixa os pesos do YOLO-World e o encoder de texto CLIP (o ultralytics faz isso sozinho).
2. Fixa o vocabulario de data/vocabulary.txt e salva models/vocab_world.pt.
3. Recarrega o modelo salvo e roda uma imagem em branco, para provar que ele abre sem rede.
4. Confere se o Ollama esta no ar e se o modelo do SLM ja esta baixado.

Depois disso, ensaie com o Wi-Fi desligado.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, slm, vocab  # noqa: E402


def main() -> int:
    v = vocab.load()
    print(f"Vocabulario: {len(v.entries)} itens ({len(v.lesson_entries())} palavras de aula, categorias: {', '.join(v.categories)})")

    from ultralytics import YOLO, YOLOWorld

    print(f"Carregando pesos base {config.BASE_WEIGHTS} (baixa na primeira vez)...")
    model = YOLOWorld(config.BASE_WEIGHTS)
    print("Fixando o vocabulario (usa o encoder CLIP, baixa na primeira vez)...")
    model.set_classes(v.prompts)
    config.VOCAB_MODEL.parent.mkdir(parents=True, exist_ok=True)
    model.save(str(config.VOCAB_MODEL))
    print(f"Salvo em {config.VOCAB_MODEL}")

    print("Recarregando o modelo salvo para testar...")
    from PIL import Image

    reloaded = YOLO(str(config.VOCAB_MODEL))
    reloaded.predict(Image.new("RGB", (640, 480), "white"), verbose=False)
    raw_names = reloaded.names
    have = set(raw_names.values() if isinstance(raw_names, dict) else raw_names)
    missing = [p for p in v.prompts if p not in have]
    if missing:
        print("ERRO: o modelo salvo nao tem todas as classes:", missing[:5])
        return 1
    print("Modelo salvo abre e responde.")

    ok, msg = slm.available()
    if ok:
        print(f"SLM: Ollama no ar e {config.OLLAMA_MODEL} disponivel.")
    else:
        print(f"SLM: {msg}")
        print(f"      Rode: ollama pull {config.OLLAMA_MODEL}")
    print("\nPronto. Agora ensaie com o Wi-Fi desligado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
