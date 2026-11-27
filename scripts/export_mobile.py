"""Prepara os modelos da versao que roda DENTRO do celular (precisa de internet, uma vez).

Faz tres coisas:
  1. exporta o YOLO-World (com o vocabulario ja fixado por prepare_offline.py) para ONNX;
  2. baixa o Qwen3 0,6B em ONNX quantizado (formato do transformers.js);
  3. grava static/mobile/vocab.json na mesma ordem das classes do modelo.

Rode antes: python scripts/prepare_offline.py
Depois:     python scripts/export_mobile.py
"""
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import vocab as vocab_mod  # noqa: E402
from app.config import VOCAB_MODEL  # noqa: E402

OUT = ROOT / "static" / "mobile"
MODELS = OUT / "models"
SLM_REPO = "onnx-community/Qwen3-0.6B-ONNX"
SLM_DIR = MODELS / "qwen3-0.6b"
SMALL = ["config.json", "generation_config.json", "tokenizer.json", "tokenizer_config.json"]


def write_vocab() -> int:
    v = vocab_mod.load()
    ents = [{"word": e.word, "pt": e.pt, "category": e.category, "art": e.art} for e in v.entries]
    (OUT / "vocab.json").write_text(json.dumps(ents, ensure_ascii=False), encoding="utf-8")
    return len(ents)


def export_yolo(n_classes: int) -> None:
    from ultralytics import YOLO

    if not Path(VOCAB_MODEL).exists():
        sys.exit(f"Não achei {VOCAB_MODEL}. Rode antes: python scripts/prepare_offline.py")
    MODELS.mkdir(parents=True, exist_ok=True)
    model = YOLO(str(VOCAB_MODEL))
    print("Exportando o YOLO-World para ONNX (pode levar alguns minutos)...")
    produced = Path(model.export(format="onnx", imgsz=640, opset=17, simplify=True, dynamic=False, half=False))
    shutil.copy(produced, MODELS / "yolo.onnx")
    print(f"  yolo.onnx: {(MODELS / 'yolo.onnx').stat().st_size / 1e6:.0f} MB")

    try:
        import numpy as np
        import onnxruntime as ort

        s = ort.InferenceSession(str(MODELS / "yolo.onnx"), providers=["CPUExecutionProvider"])
        out = s.run(None, {s.get_inputs()[0].name: np.zeros((1, 3, 640, 640), np.float32)})[0]
        print(f"  saída do modelo: {out.shape} (esperado 1 x {4 + n_classes} x 8400)")
        if out.shape[1] != 4 + n_classes:
            sys.exit("O número de classes do modelo não bate com o vocabulário. Rode prepare_offline.py de novo.")
    except ImportError:
        print("  (onnxruntime não instalado, pulei a conferência da saída; a página confere ao abrir)")


def download_slm() -> None:
    from huggingface_hub import HfApi, hf_hub_download

    files = HfApi().list_repo_files(SLM_REPO)
    wanted = [f for f in SMALL if f in files]
    # q4f16 roda na GPU do celular (WebGPU), q4 e o reserva para CPU
    wanted += [f for f in files if f.startswith(("onnx/model_q4.onnx", "onnx/model_q4f16.onnx"))]
    missing = [f for f in SMALL if f not in files]
    if missing or not any(f.startswith("onnx/model_q4") for f in wanted):
        sys.exit(f"O repositório {SLM_REPO} não tem os arquivos esperados. Faltando: {missing or 'modelos q4'}")
    SLM_DIR.mkdir(parents=True, exist_ok=True)
    for f in wanted:
        print(f"Baixando {f} ...")
        p = hf_hub_download(SLM_REPO, f)
        dest = SLM_DIR / f
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(p, dest)
    total = sum(p.stat().st_size for p in SLM_DIR.rglob("*") if p.is_file())
    print(f"  SLM: {total / 1e6:.0f} MB em {SLM_DIR}")


def pack() -> Path:
    """Junta tudo numa pasta autonoma e zipa: e esse zip que vai para o celular."""
    if not (MODELS / "yolo.onnx").exists() or not SLM_DIR.exists():
        sys.exit("Faltam os modelos em static/mobile/models. Rode o script inteiro.")
    zpath = ROOT / "ingles_celular.zip"
    zpath.unlink(missing_ok=True)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(OUT.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, Path("ingles_celular") / f.relative_to(OUT))
    print(f"  {zpath.name}: {zpath.stat().st_size / 1e6:.0f} MB")
    return zpath


def main() -> None:
    n = write_vocab()
    print(f"vocab.json gravado com {n} palavras.")
    export_yolo(n)
    download_slm()
    print("Montando o pacote para o celular...")
    pack()
    print("\nPronto. Copie ingles_celular.zip para o celular e siga o LEIAME.txt que está dentro dele.")
    print("Para testar pelo notebook em vez disso: run_mobile.bat --local-ai e abra /mobile no celular.")


if __name__ == "__main__":
    main()
