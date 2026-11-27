"""Monta a aula: o SLM escreve a frase, o codigo valida, e ha frase pronta de reserva.

Regras do projeto:
- A palavra e a traducao vem da tabela (vocab.py), nunca do SLM.
- O SLM so escreve UMA frase em volta da palavra, dentro de limites de tamanho.
- Se a frase nao passar na validacao (ou o SLM falhar), usa-se um modelo de frase pronto.
"""
from __future__ import annotations

import random
import re
import time
from typing import Callable

from . import slm
from .config import SLM_ATTEMPTS
from .vocab import Entry, Vocabulary

# nivel -> (minimo de palavras, maximo de palavras, instrucao para o SLM)
LEVELS: dict[str, tuple[int, int, str]] = {
    "beginner": (4, 8, "beginner level: 4 to 8 words, simple present tense, easy everyday words."),
    "intermediate": (8, 18, "intermediate level: 9 to 16 words, you may use the past tense, an adjective or a reason."),
    "advanced": (16, 28, "advanced level: 17 to 26 words, one longer sentence with a clause such as because, although, if or which."),
}

# Varios exemplos por nivel: a cada pedido sorteamos 2, para o SLM nao decorar uma frase so
# (o ensaio mostrou o modelo copiando "She forgot her bottle at school..." para outras palavras).
EXAMPLES: dict[str, list[tuple[str, str]]] = {
    "beginner": [
        ("apple", "I eat an apple every day."),
        ("chair", "The chair is next to the table."),
        ("dog", "The dog runs in the park."),
        ("book", "I read a book at night."),
        ("clock", "The clock is on the wall."),
        ("car", "My father has a red car."),
    ],
    "intermediate": [
        ("bottle", "She forgot her bottle at school, so she bought another one."),
        ("bus", "We missed the bus this morning, so we walked to work together."),
        ("lamp", "The lamp on my desk broke yesterday, so I need a new one."),
        ("guitar", "He practices the guitar every afternoon because he wants to join a band."),
        ("umbrella", "It started to rain, but she had an umbrella in her bag."),
        ("pencil", "I borrowed a pencil from my friend before the exam started."),
    ],
    "advanced": [
        ("bottle", "She forgot her bottle at school, so she bought another one, but later she found the first one in her bag."),
        ("bus", "We missed the bus this morning, so we walked to work together, and we arrived only ten minutes late."),
        ("lamp", "The lamp on my desk broke yesterday, so I need to buy a new one before the exam next week."),
        ("guitar", "He practices the guitar every afternoon because he wants to join a band, and he hopes to play on stage soon."),
        ("umbrella", "It started to rain, but she had an umbrella in her bag, so she stayed dry while everyone else got wet."),
        ("pencil", "I borrowed a pencil from my friend before the exam started, and I forgot to give it back after class."),
    ],
}

FALLBACKS: dict[str, list[str]] = {
    "beginner": [
        "This is {art_word}.",
        "I can see {art_word} here.",
        "Look at the {word} on the table.",
        "Do you have {art_word}?",
    ],
    "intermediate": [
        "Yesterday I saw {art_word} and I wanted to take a picture of it.",
        "Where did you put the {word} that we bought last week?",
        "I would like to learn more about {art_word} before the weekend.",
        "My friend asked me if I had ever seen {art_word} before.",
    ],
    "advanced": [
        "Although I had seen {art_word} before, I never imagined how useful it could be until last week.",
        "My friend told me that {art_word} would be easy to find, but we looked everywhere before we found one.",
        "If you ever need {art_word}, remember that you can usually find one at a small store near the station.",
        "Yesterday I saw {art_word} on my way home, and I stopped to take a picture because it looked interesting.",
    ],
}

FALLBACKS_BY_CATEGORY: dict[str, dict[str, list[str]]] = {
    "animals": {
        "beginner": ["I can see {art_word} at the zoo.", "The {word} is very big today."],
        "intermediate": ["Yesterday we went to the zoo and saw {art_word} near the water."],
        "advanced": ["Yesterday we visited the zoo and saw {art_word} near the water, which made the children very excited."],
    },
    "food": {
        "beginner": ["I want {art_word}, please.", "I like to eat {art_word}."],
        "intermediate": ["For lunch today I would like to eat {art_word} with my family."],
        "advanced": ["For dinner tonight I would like to eat {art_word} with my family, because it is my favorite meal."],
    },
}

SCHEMA = {
    "type": "object",
    "properties": {"sentence": {"type": "string"}},
    "required": ["sentence"],
}

_BAD_FRAGMENTS = ("{", "}", "translation", "portuguese", "português", "json")


def _normalize(text: str) -> str:
    return (
        text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').strip()
    )


def validate(sentence: str, entry: Entry, level: str, previous: str | None = None) -> tuple[bool, str]:
    """Devolve (ok, motivo). O motivo vai para o log e para a avaliacao."""
    s = _normalize(sentence or "")
    lo, hi, _ = LEVELS[level]
    if not s:
        return False, "vazia"
    if "\n" in s or len(s) > 180:
        return False, "formato"
    if not re.fullmatch(r"[A-Za-z0-9 ,.'!?;:\"\-]+", s):
        return False, "caracteres_fora_do_ingles"
    if s[-1] not in ".!?":
        return False, "sem_pontuacao_final"
    if re.search(r"[.!?]\s+\S", s):
        return False, "mais_de_uma_frase"
    n = len(s.split())
    if n < lo or n > hi:
        return False, f"tamanho_{n}_palavras"
    if not re.search(rf"\b{re.escape(entry.word)}(s|es)?\b", s, re.IGNORECASE):
        return False, "sem_a_palavra"
    low = s.lower()
    if any(b in low for b in _BAD_FRAGMENTS):
        return False, "texto_estranho"
    if previous and s.lower() == previous.lower():
        return False, "repetida"
    return True, "ok"


def build_prompt(entry: Entry, level: str, rng: random.Random | None = None) -> tuple[str, str]:
    rng = rng or random
    _, _, rule = LEVELS[level]
    pool = [(w, s) for w, s in EXAMPLES[level] if w != entry.word]
    examples = rng.sample(pool, k=min(2, len(pool)))
    shots = "\n".join(f'Word: {w}\nAnswer: {{"sentence": "{s}"}}' for w, s in examples)
    system = (
        "You are a patient English teacher for Brazilian students. "
        "Reply only with JSON that has the key \"sentence\"."
    )
    user = (
        f'Write ONE new English sentence that contains the word "{entry.word}" exactly as written. '
        f"Level: {rule} The sentence must be about \"{entry.word}\", not about the examples. "
        f"Do not copy the examples. Do not translate. Do not explain.\n\n"
        f"{shots}\n\nWord: {entry.word}\nAnswer: /no_think"
    )
    return system, user


def fallback_sentence(entry: Entry, level: str, previous: str | None = None, rng: random.Random | None = None) -> str:
    rng = rng or random
    pool = list(FALLBACKS[level]) + FALLBACKS_BY_CATEGORY.get(entry.category, {}).get(level, [])
    options = [t.format(word=entry.word, art_word=entry.with_art) for t in pool]
    options = [o for o in options if o.lower() != (previous or "").lower()] or options
    return rng.choice(options)


def generate(
    entry: Entry,
    level: str,
    previous: str | None = None,
    slm_fn: Callable[..., dict] | None = None,
    attempts: int = SLM_ATTEMPTS,
) -> dict:
    """Gera a aula. Nunca levanta excecao: em caso de falha cai na frase pronta."""
    if level not in LEVELS:
        level = "beginner"
    slm_fn = slm_fn or slm.chat_json
    log: list[dict] = []
    sentence: str | None = None
    source = "fallback"
    t0 = time.perf_counter()
    for _ in range(max(0, attempts)):
        system, user = build_prompt(entry, level)  # exemplos sorteados de novo a cada tentativa
        try:
            data = slm_fn(system, user, SCHEMA)
            candidate = _normalize(str(data.get("sentence", "")))
        except Exception as exc:  # noqa: BLE001
            log.append({"sentence": "", "ok": False, "reason": f"erro_slm_{exc.__class__.__name__}"})
            break  # SLM fora do ar: nao adianta repetir
        ok, reason = validate(candidate, entry, level, previous)
        log.append({"sentence": candidate, "ok": ok, "reason": reason})
        if ok:
            sentence, source = candidate, "slm"
            break
    slm_ms = int((time.perf_counter() - t0) * 1000)
    if sentence is None:
        sentence = fallback_sentence(entry, level, previous)
    return {
        "word": entry.word,
        "pt": entry.pt,
        "article": entry.art,
        "level": level,
        "sentence": sentence,
        "source": source,
        "slm_ms": slm_ms,
        "attempts": log,
    }


# ---------------------------------------------------------------- traducao da frase (so para o visitante ler)

TRANSLATE_SCHEMA = {
    "type": "object",
    "properties": {"pt": {"type": "string"}},
    "required": ["pt"],
}


def build_translate_prompt(entry: Entry, sentence: str) -> tuple[str, str]:
    system = (
        "You translate short English sentences into Brazilian Portuguese. "
        "Reply only with JSON that has the key \"pt\"."
    )
    user = (
        f'Translate the sentence into Brazilian Portuguese. In this sentence "{entry.word}" means "{entry.pt}". '
        "Do not explain.\n\n"
        'Sentence: I eat an apple every day.\nAnswer: {"pt": "Eu como uma maçã todos os dias."}\n\n'
        f"Sentence: {sentence}\nAnswer: /no_think"
    )
    return system, user


def validate_translation(pt: str, entry: Entry) -> tuple[bool, str]:
    t = _normalize(pt or "")
    if not t:
        return False, "vazia"
    if "\n" in t or len(t) > 220:
        return False, "formato"
    if any(b in t for b in ("{", "}")):
        return False, "texto_estranho"
    if t[-1] not in ".!?":
        return False, "sem_pontuacao_final"
    if _plain(entry.pt) not in _plain(t):
        return False, "sem_a_palavra_em_portugues"
    return True, "ok"


def translate(entry: Entry, sentence: str, slm_fn: Callable[..., dict] | None = None, attempts: int = 2) -> dict:
    """Traduz a frase para o portugues. Nunca levanta excecao: se nao passar na checagem, pt = None."""
    slm_fn = slm_fn or slm.chat_json
    system, user = build_translate_prompt(entry, sentence)
    log: list[dict] = []
    pt: str | None = None
    t0 = time.perf_counter()
    for _ in range(max(0, attempts)):
        try:
            data = slm_fn(system, user, TRANSLATE_SCHEMA, temperature=0.2)
            candidate = _normalize(str(data.get("pt", "")))
        except Exception as exc:  # noqa: BLE001
            log.append({"pt": "", "ok": False, "reason": f"erro_slm_{exc.__class__.__name__}"})
            break
        ok, reason = validate_translation(candidate, entry)
        log.append({"pt": candidate, "ok": ok, "reason": reason})
        if ok:
            pt = candidate
            break
    return {"pt": pt, "ms": int((time.perf_counter() - t0) * 1000), "attempts": log}


# ---------------------------------------------------------------- foco por pedido

CATEGORY_HELP = {
    "food": "fruits, vegetables, snacks and meals",
    "kitchen": "cups, plates, cutlery and kitchen appliances",
    "furniture": "furniture and things in a room",
    "electronics": "computers, screens and electronic devices",
    "clothing": "clothes, bags and accessories",
    "school": "school and office supplies",
    "tools": "tools, batteries and cleaning items",
    "toys": "toys, sports and musical instruments",
    "vehicles": "vehicles and traffic signs",
    "animals": "animals",
    "nature": "plants and flowers",
    "bathroom": "personal care and hygiene",
    "home": "other household items",
}

_KEYWORDS = {
    "food": ["fruta", "comida", "comer", "alimento", "legume", "food", "fruit", "vegetable", "snack"],
    "kitchen": ["cozinha", "kitchen", "copo", "prato", "talher"],
    "furniture": ["movel", "moveis", "sala", "quarto", "furniture"],
    "electronics": ["eletronico", "tecnologia", "computador", "electronic", "tech", "gadget"],
    "clothing": ["roupa", "vestuario", "acessorio", "clothes", "clothing", "bolsa"],
    "school": ["escola", "escritorio", "material", "estudo", "school", "office"],
    "tools": ["ferramenta", "limpeza", "tool"],
    "toys": ["brinquedo", "esporte", "jogo", "musica", "toy", "sport", "game"],
    "vehicles": ["veiculo", "carro", "transporte", "transito", "vehicle", "traffic"],
    "animals": ["animal", "animais", "bicho", "pet"],
    "nature": ["natureza", "planta", "flor", "nature", "plant"],
    "bathroom": ["banheiro", "higiene", "bathroom"],
    "home": ["casa", "home", "house", "decoracao"],
}


def _plain(text: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


_ALL_WORDS = ("tudo", "todas", "todos", "qualquer", "all", "anything", "everything")


def keyword_focus(text: str, valid: list[str]) -> list[str]:
    plain = _plain(text)
    return [c for c in valid if c in valid and any(k in plain for k in _KEYWORDS.get(c, []))]


def interpret_focus(text: str, vocab: Vocabulary, slm_fn: Callable[..., dict] | None = None) -> dict:
    """Transforma um pedido livre ("so frutas") em categorias. None em categories = tudo."""
    text = (text or "").strip()
    valid = vocab.categories
    if not text or any(w in _plain(text).split() for w in _ALL_WORDS):
        return {"categories": None, "source": "padrao"}
    slm_fn = slm_fn or slm.chat_json
    schema = {
        "type": "object",
        "properties": {"categories": {"type": "array", "items": {"type": "string", "enum": valid}}},
        "required": ["categories"],
    }
    help_text = "\n".join(f"- {c}: {CATEGORY_HELP.get(c, c)}" for c in valid)
    system = "You pick object categories for a vocabulary game. Reply only with JSON."
    user = (
        f"The visitor asked (in Portuguese or English): \"{text}\"\n"
        f"Choose the categories that match the request, from this list only:\n{help_text}\n"
        'Answer like {"categories": ["food"]}. /no_think'
    )
    try:
        data = slm_fn(system, user, schema, temperature=0.1)
        chosen = [c for c in data.get("categories", []) if c in valid]
        if chosen:
            return {"categories": chosen, "source": "slm"}
    except Exception:  # noqa: BLE001
        pass
    chosen = keyword_focus(text, valid)
    if chosen:
        return {"categories": chosen, "source": "palavras-chave"}
    return {"categories": None, "source": "nao_entendi"}
