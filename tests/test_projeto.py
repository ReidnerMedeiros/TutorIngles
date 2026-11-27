import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import lesson, vocab  # noqa: E402
from app.detector import Detection, clean, iou  # noqa: E402
from app.stats import Stats  # noqa: E402

V = vocab.load()
LESSON_ENTRIES = V.lesson_entries()


def test_vocabulario_carrega_e_nao_repete():
    assert len(LESSON_ENTRIES) > 100
    assert len(V.categories) >= 10
    assert all(e.pt for e in V.entries)


def test_artigos():
    assert V.by_word["apple"].with_art == "an apple"
    assert V.by_word["umbrella"].with_art == "an umbrella"
    assert V.by_word["dog"].with_art == "a dog"
    assert V.by_word["scissors"].with_art == "a pair of scissors"
    assert V.by_word["bread"].with_art == "a piece of bread"


@pytest.mark.parametrize("level", list(lesson.LEVELS))
def test_toda_frase_de_reserva_passa_na_validacao(level):
    """Garante que a rede de seguranca nunca produz uma frase que a propria validacao recusaria."""
    for e in LESSON_ENTRIES:
        pool = list(lesson.FALLBACKS[level]) + lesson.FALLBACKS_BY_CATEGORY.get(e.category, {}).get(level, [])
        for t in pool:
            s = t.format(word=e.word, art_word=e.with_art)
            ok, why = lesson.validate(s, e, level)
            assert ok, f"{e.word}/{level}: {s!r} -> {why}"


def test_validacao_rejeita_o_que_deve():
    apple = V.by_word["apple"]
    assert lesson.validate("I eat an apple every day.", apple, "beginner") == (True, "ok")
    assert lesson.validate("I eat a pear every day.", apple, "beginner")[1] == "sem_a_palavra"
    assert lesson.validate("Eu como uma maçã apple.", apple, "beginner")[1] == "caracteres_fora_do_ingles"
    assert lesson.validate("Apple.", apple, "beginner")[1].startswith("tamanho")
    assert lesson.validate("I eat an apple every day", apple, "beginner")[1] == "sem_pontuacao_final"
    assert lesson.validate("I like apples. They are red.", apple, "beginner")[1] == "mais_de_uma_frase"
    assert lesson.validate("", apple, "beginner")[1] == "vazia"
    assert lesson.validate("I eat an apple every day.", apple, "beginner", previous="i eat an apple every day.")[1] == "repetida"
    assert lesson.validate("I like apples a lot.", apple, "beginner")[0] is True  # plural aceito


def test_generate_usa_slm_quando_a_frase_e_boa():
    e = V.by_word["bottle"]
    out = lesson.generate(e, "beginner", slm_fn=lambda *a, **k: {"sentence": "The bottle is on the table."})
    assert out["source"] == "slm" and out["pt"] == "garrafa"


def test_generate_cai_na_reserva_se_o_slm_errar_ou_cair():
    e = V.by_word["bottle"]
    bad = lesson.generate(e, "beginner", slm_fn=lambda *a, **k: {"sentence": "A garrafa esta aqui."})
    assert bad["source"] == "fallback" and len(bad["attempts"]) == lesson.SLM_ATTEMPTS

    def boom(*a, **k):
        raise ConnectionError("ollama fora do ar")

    down = lesson.generate(e, "intermediate", slm_fn=boom)
    assert down["source"] == "fallback" and len(down["attempts"]) == 1
    assert lesson.validate(down["sentence"], e, "intermediate")[0]


def test_generate_tenta_de_novo_e_aceita_a_segunda():
    e = V.by_word["dog"]
    answers = iter([{"sentence": "Cachorro."}, {"sentence": "The dog is very happy today."}])
    out = lesson.generate(e, "beginner", slm_fn=lambda *a, **k: next(answers))
    assert out["source"] == "slm" and len(out["attempts"]) == 2


def test_traducao_da_frase():
    e = V.by_word["bottle"]
    ok = lesson.translate(e, "The bottle is on the table.", slm_fn=lambda *a, **k: {"pt": "A garrafa está na mesa."})
    assert ok["pt"] == "A garrafa está na mesa."
    # traducao sem a palavra em portugues e rejeitada, e na segunda tentativa aceita
    answers = iter([{"pt": "Isto esta na mesa."}, {"pt": "A garrafa esta na mesa."}])
    again = lesson.translate(e, "The bottle is on the table.", slm_fn=lambda *a, **k: next(answers))
    assert again["pt"] == "A garrafa esta na mesa." and len(again["attempts"]) == 2
    bad = lesson.translate(e, "The bottle is on the table.", slm_fn=lambda *a, **k: {"pt": "Texto sem nada."})
    assert bad["pt"] is None

    def boom(*a, **k):
        raise ConnectionError("fora do ar")

    assert lesson.translate(e, "The bottle is here.", slm_fn=boom)["pt"] is None


@pytest.mark.parametrize("level", list(lesson.LEVELS))
def test_exemplos_do_prompt_sao_validos_e_variam(level):
    lo, hi, _ = lesson.LEVELS[level]
    import re
    for w, sent in lesson.EXAMPLES[level]:
        assert lo <= len(sent.split()) <= hi, (w, sent)
        assert re.search(rf"\b{re.escape(w)}", sent, re.IGNORECASE), (w, sent)
    e = V.by_word["pizza"]
    seen = set()
    for i in range(40):
        _, user = lesson.build_prompt(e, level)
        assert f'the word "{e.word}"' in user and "Do not copy the examples" in user
        seen.add(user)
    assert len(seen) > 1
    # o exemplo nunca usa a propria palavra pedida
    e2 = V.by_word[lesson.EXAMPLES[level][0][0]]
    for _ in range(30):
        _, user = lesson.build_prompt(e2, level)
        assert f"Word: {e2.word}\nAnswer: {{" not in user.split(f"Word: {e2.word}\nAnswer: /no_think")[0]


def test_foco_com_slm_e_sem_slm():
    ok = lesson.interpret_focus("só frutas", V, slm_fn=lambda *a, **k: {"categories": ["food", "inventada"]})
    assert ok == {"categories": ["food"], "source": "slm"}

    def boom(*a, **k):
        raise TimeoutError

    kw = lesson.interpret_focus("quero ver animais", V, slm_fn=boom)
    assert kw == {"categories": ["animals"], "source": "palavras-chave"}
    assert lesson.interpret_focus("tudo", V)["categories"] is None
    assert lesson.interpret_focus("blablabla", V, slm_fn=boom)["source"] == "nao_entendi"


def _det(word, conf, box):
    return Detection(V.by_word[word], conf, box)


def test_iou():
    assert iou((0, 0, 1, 1), (0, 0, 1, 1)) == 1.0
    assert iou((0, 0, 0.5, 0.5), (0.6, 0.6, 1, 1)) == 0.0


def test_isca_apaga_a_aula_que_cobre_a_mesma_area():
    box = (0.2, 0.2, 0.6, 0.8)
    dets = [_det("smartphone", 0.8, box), _det("remote control", 0.5, box), _det("apple", 0.4, (0.7, 0.1, 0.9, 0.3))]
    out = clean(dets, None)
    assert [d.entry.word for d in out] == ["apple"]


def test_isca_mais_fraca_nao_apaga():
    box = (0.2, 0.2, 0.6, 0.8)
    out = clean([_det("hand", 0.3, box), _det("apple", 0.6, box)], None)
    assert [d.entry.word for d in out] == ["apple"]


def test_filtro_de_categorias_e_ordem():
    dets = [_det("apple", 0.5, (0, 0, 0.2, 0.2)), _det("dog", 0.9, (0.5, 0.5, 0.9, 0.9)), _det("banana", 0.7, (0.3, 0.1, 0.5, 0.3))]
    assert [d.entry.word for d in clean(dets, None)] == ["dog", "banana", "apple"]
    assert [d.entry.word for d in clean(dets, {"food"})] == ["banana", "apple"]


# ---------------------------------------------------------------- API com detector e SLM falsos
class FakeDetector:
    def detect(self, data, conf, categories):
        dets = [_det("apple", 0.9, (0.1, 0.1, 0.4, 0.4)), _det("dog", 0.8, (0.5, 0.5, 0.9, 0.9))]
        return clean(dets, categories)


@pytest.fixture()
def client(tmp_path):
    from fastapi.testclient import TestClient

    from app.main import create_app

    def fake_slm(system, user, schema, **kw):
        if "categories" in schema["properties"]:
            return {"categories": ["animals"]}
        if "pt" in schema["properties"]:
            return {"pt": "O cachorro está na mesa."}
        for e in LESSON_ENTRIES:
            if f'the word "{e.word}"' in user:
                return {"sentence": f"I can see the {e.word} on the table."}
        return {"sentence": ""}

    app = create_app(detector=FakeDetector(), slm_fn=fake_slm, stats=Stats(tmp_path))
    with TestClient(app) as c:
        yield c


def test_api_fluxo_completo(client):
    st = client.get("/api/status").json()
    assert st["detector_ok"] and st["palavras"] > 100

    r = client.post("/api/detect", content=b"\xff\xd8fake", headers={"Content-Type": "image/jpeg"})
    assert r.status_code == 200
    assert [d["word"] for d in r.json()["detections"]] == ["apple", "dog"]

    focus = client.post("/api/focus", json={"text": "animais"}).json()
    assert focus["categories"] == ["animals"]
    r = client.post("/api/detect", content=b"x", headers={"Content-Type": "image/jpeg"})
    assert [d["word"] for d in r.json()["detections"]] == ["dog"]

    les = client.post("/api/lesson", json={"word": "dog", "level": "beginner"}).json()
    assert les["source"] == "slm" and les["pt"] == "cachorro" and "dog" in les["sentence"]

    tr = client.post("/api/translate", json={"word": "dog", "sentence": les["sentence"]}).json()
    assert tr["pt"] == "O cachorro está na mesa."
    assert client.post("/api/translate", json={"word": "person", "sentence": "x."}).status_code == 404
    assert client.post("/api/translate", json={"word": "dog", "sentence": " "}).status_code == 400

    assert client.post("/api/lesson", json={"word": "person"}).status_code == 404
    assert client.post("/api/lesson", json={"word": "xyz"}).status_code == 404
    assert client.post("/api/detect", content=b"").status_code == 400

    s = client.get("/api/stats").json()
    assert s["aulas"] == 1 and s["taxa_slm_aprovado"] == 1.0 and s["deteccoes"] == 2


def test_pagina_inicial(client):
    r = client.get("/")
    assert r.status_code == 200 and "Professor de inglês por imagem" in r.text
    assert client.get("/static/app.js").status_code == 200
