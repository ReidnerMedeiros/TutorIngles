"""Tabela fixa de vocabulario: palavra em ingles, traducao, categoria e artigo.

A traducao para o portugues vem daqui, nunca do SLM.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import VOCAB_FILE

IGNORE = "ignore"


@dataclass(frozen=True)
class Entry:
    word: str
    pt: str
    category: str
    prompt: str  # texto que o YOLO-World recebe
    art: str  # "a", "an", "a piece of"...

    @property
    def with_art(self) -> str:
        return f"{self.art} {self.word}"

    @property
    def lesson(self) -> bool:
        return self.category != IGNORE


def _article(word: str) -> str:
    return "an" if word[0].lower() in "aeiou" else "a"


class Vocabulary:
    def __init__(self, entries: list[Entry]):
        words = [e.word for e in entries]
        prompts = [e.prompt for e in entries]
        if len(set(words)) != len(words):
            dup = sorted({w for w in words if words.count(w) > 1})
            raise ValueError(f"Palavras repetidas no vocabulario: {dup}")
        if len(set(prompts)) != len(prompts):
            dup = sorted({p for p in prompts if prompts.count(p) > 1})
            raise ValueError(f"Prompts repetidos no vocabulario: {dup}")
        self.entries = entries
        self.by_word = {e.word: e for e in entries}
        self.by_prompt = {e.prompt: e for e in entries}

    @property
    def prompts(self) -> list[str]:
        return [e.prompt for e in self.entries]

    @property
    def categories(self) -> list[str]:
        seen: list[str] = []
        for e in self.entries:
            if e.lesson and e.category not in seen:
                seen.append(e.category)
        return seen

    def lesson_entries(self) -> list[Entry]:
        return [e for e in self.entries if e.lesson]


def load(path: Path | str | None = None) -> Vocabulary:
    path = Path(path) if path else VOCAB_FILE
    entries: list[Entry] = []
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 3 or not all(parts[:3]):
            raise ValueError(f"{path.name}, linha {n}: esperado palavra|pt|categoria")
        parts += [""] * (5 - len(parts))
        word, pt, category, prompt, art = parts[:5]
        entries.append(
            Entry(
                word=word.lower(),
                pt=pt,
                category=category.lower(),
                prompt=(prompt or word).lower(),
                art=art or _article(word),
            )
        )
    return Vocabulary(entries)
