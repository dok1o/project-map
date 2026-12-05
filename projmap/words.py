"""Words: how text is cut into words, word endings, and the small table that links Russian and English words."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

STOP = set("""и в во на по с со к у о об от до за из для при или не но а что как это все всё мне мой моя наш ли же бы то так где когда если чтобы нужно надо
the a an to of in for and or is are be it this that with on at by from""".split())
SPLIT = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[А-ЯЁа-яё]+|\d{2,}")
# Russian endings, longest first. At least three letters must remain.
ENDS = re.compile(r"(?:иями|ями|ами|иях|ях|ах|ией|иям|ием|ого|его|ому|ему|ыми|ими|ться|тся|лись|лось|лась|ешь|ишь|ете|ите|ают|яют|уют|ает|яет|ует|ать|ять|ить|еть|уть|ала|яла|ила|ела|али|яли|или|ели|"
                  r"ией|ый|ий|ой|ая|яя|ое|ее|ые|ие|ых|их|ую|юю|ым|им|ом|ем|ам|ям|ов|ев|ей|ия|ии|ию|ал|ял|ил|ел|ут|ют|ат|ят|ет|ит|а|я|о|е|ы|и|у|ю|ь|й)$")
DERIVED = re.compile(r"(?:ирова|ова|ева|ени|ани|ност|к|н)$")


def split(text: str) -> list[str]:
    return [w.lower() for w in SPLIT.findall(text)]


@lru_cache(60_000)
def stem(w: str) -> str:
    """The unchanging part of a word. Empty for words that say nothing."""
    if w in STOP or len(w) < 2:
        return ""
    if "а" <= w[0] <= "я" or w[0] == "ё":
        w = w.replace("ё", "е")
        for rule in (ENDS, DERIVED):
            m = rule.search(w)
            if m and m.start() >= 3:
                w = w[: m.start()]
        return w
    for endings in (("ies", "es", "s"), ("ing", "ed", "er")):
        for end in endings:
            if w.endswith(end) and len(w) - len(end) >= 3 and not w.endswith("ss"):
                w = w[: -len(end)] + ("y" if end == "ies" else "")
                break
    return w.rstrip("e") if len(w) > 3 else w


@lru_cache(1)
def table() -> dict[str, list[tuple[str, float]]]:
    """word -> related words with their closeness. Built by tools/train.py."""
    out: dict[str, list[tuple[str, float]]] = {}
    f = Path(__file__).with_name("words.txt")
    for line in f.read_text("utf8").splitlines() if f.exists() else []:
        w, *rest = line.split(" ")
        out[w] = [(r.rstrip("0123456789"), int(re.search(r"\d+$", r)[0]) / 100) for r in rest]
    return out
