"""Servidor FastAPI. Rode com: python -m uvicorn app.main:app --port 8000"""
from __future__ import annotations

import mimetypes
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import lesson as lesson_mod
from . import slm, vocab as vocab_mod
from .config import DET_CONF, OLLAMA_MODEL, STATIC_DIR
from .stats import Stats


mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("text/javascript", ".mjs")


class LessonIn(BaseModel):
    word: str
    level: str = "beginner"
    previous: str | None = None


class TranslateIn(BaseModel):
    word: str
    sentence: str


class FocusIn(BaseModel):
    text: str = ""


def create_app(detector=None, slm_fn=None, vocabulary=None, stats=None) -> FastAPI:
    """Fabrica do app. Os parametros existem para os testes injetarem detector e SLM falsos."""
    state: dict = {
        "vocab": vocabulary or vocab_mod.load(),
        "detector": detector,
        "detector_error": None,
        "stats": stats or Stats(),
        "categories": None,  # None = todas
        "slm_fn": slm_fn,
    }

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if state["detector"] is None:
            try:
                from .detector import Detector

                state["detector"] = Detector(state["vocab"])
            except Exception as exc:  # noqa: BLE001
                state["detector_error"] = str(exc)
        yield

    app = FastAPI(title="Professor de ingles por imagem", lifespan=lifespan)

    @app.get("/api/status")
    def status():
        ok, msg = slm.available() if state["slm_fn"] is None else (True, "simulado")
        return {
            "detector_ok": state["detector"] is not None,
            "detector_msg": state["detector_error"] or "ok",
            "slm_ok": ok,
            "slm_msg": msg,
            "slm_model": OLLAMA_MODEL,
            "palavras": len(state["vocab"].lesson_entries()),
            "categorias": state["vocab"].categories,
            "foco": state["categories"],
        }

    @app.post("/api/detect")
    async def detect(request: Request, conf: float = DET_CONF):
        if state["detector"] is None:
            raise HTTPException(503, state["detector_error"] or "Detector ainda nao carregado")
        data = await request.body()
        if not data:
            raise HTTPException(400, "Imagem vazia")
        cats = set(state["categories"]) if state["categories"] else None
        t0 = time.perf_counter()
        try:
            dets = await run_in_threadpool(state["detector"].detect, data, conf, cats)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(400, f"Nao consegui ler a imagem: {exc.__class__.__name__}") from exc
        ms = int((time.perf_counter() - t0) * 1000)
        state["stats"].add_detect(ms)
        return {"ms": ms, "detections": [d.to_dict() for d in dets[:6]]}

    @app.post("/api/lesson")
    def make_lesson(body: LessonIn):
        entry = state["vocab"].by_word.get(body.word.lower())
        if entry is None or not entry.lesson:
            raise HTTPException(404, "Palavra fora do vocabulario")
        result = lesson_mod.generate(entry, body.level, body.previous, slm_fn=state["slm_fn"])
        state["stats"].add_lesson(result)
        return result

    @app.post("/api/translate")
    def translate_sentence(body: TranslateIn):
        entry = state["vocab"].by_word.get(body.word.lower())
        if entry is None or not entry.lesson:
            raise HTTPException(404, "Palavra fora do vocabulario")
        if not body.sentence.strip() or len(body.sentence) > 200:
            raise HTTPException(400, "Frase invalida")
        return lesson_mod.translate(entry, body.sentence, slm_fn=state["slm_fn"])

    @app.post("/api/focus")
    def set_focus(body: FocusIn):
        result = lesson_mod.interpret_focus(body.text, state["vocab"], slm_fn=state["slm_fn"])
        state["categories"] = result["categories"]
        return result

    @app.get("/api/stats")
    def get_stats():
        return state["stats"].summary()

    @app.get("/")
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/mobile")
    def mobile_page():
        return RedirectResponse("/static/mobile/index.html")

    @app.middleware("http")
    async def isolate_mobile(request: Request, call_next):
        # Isolamento de origem libera varias threads no WebAssembly do celular (onnxruntime-web).
        resp = await call_next(request)
        if request.url.path.startswith("/static/mobile"):
            resp.headers["Cross-Origin-Opener-Policy"] = "same-origin"
            resp.headers["Cross-Origin-Embedder-Policy"] = "require-corp"
        return resp

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
