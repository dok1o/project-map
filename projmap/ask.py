"""What a person asks for: which words matter, what kind of file it is, and how many requests are in one line."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from projmap.words import STOP, stem

# name -> (words in a request, file types, how much other types lose). A clear word such as «эксель» weighs more than a loose one such as «документ».
IMAGES = "png jpg jpeg gif webp bmp svg heic tif tiff"
KINDS = {
    "Word": (r"ворд\w*|word|docx?|док[ие]?", "docx doc odt rtf docm", 0.45),
    "Excel": (r"[эеи]к?с[еэ]л\w*|excel|xlsx?", "xlsx xls xlsm ods csv", 0.45),
    "презентация": (r"през[еи]нтаци\w*|през[ауыек]|презентухи?|слайд\w*|поверпоинт\w*|powerpoint|поинт\w*|pptx?|ппт", "pptx ppt odp pps ppsx", 0.6),
    "PDF": (r"пдф\w*|pdf", "pdf", 0.45),
    "таблица": (r"таблиц\w*|таблич\w*", "xlsx xls xlsm ods csv", 0.75),
    "картинка": (r"фото|фотограф\w*|фотк\w*|фоток|картинк\w*|картинок|изображени\w*|скрин\w*|сним(?:ок|к\w*)", IMAGES, 0.7),
    "скан": (r"скан(?:ы|а|ов|у)?", IMAGES + " pdf", 0.85),
    "видео": (r"видео|видос\w*|видик\w*|ролик\w*", "mp4 mov avi mkv webm", 0.7),
    "аудио": (r"аудио|песн\w*|музык\w*", "mp3 wav ogg m4a flac", 0.7),
    "архив": (r"архив(?:ы|а|ов|у|е)?|zip|зип", "zip rar 7z gz", 0.85),
    "документ": (r"документ(?:ы|а|ов|у|ом|е|ик|ики)?", "docx doc odt rtf pdf xlsx xls pptx ppt txt md", 0.9),
    "папка": (r"папк\w*|папочк\w*|папок|каталог\w*|директори\w*|folder", "", 0.35),
}
SAID = {k: re.compile(v[0], re.I) for k, v in KINDS.items()}
TYPES: dict[str, set[str]] = {k: {"." + e for e in v[1].split()} for k, v in KINDS.items()}
IN_NAME = {"презентация", "таблица", "картинка", "скан", "видео", "аудио", "архив"}  # these words are often a part of the name too
COMMAND = re.compile(r"найд\w*|найти|найт[иь]|ищи|искать|ищу|поищи|отыщи|покаж\w*|показать|откр(?:ой|ойте|ыть)|да(?:й|йте|вай)|скин\w*|выведи|достань|нуж(?:ен|на|ны|но)|хочу|надо|find|show|open|get")
FILLER = re.compile(r"файл\w*|file|лежит|лежат|находится|находятся|есть|был[аио]?|пожалуйста|плиз|там|тут|здесь|как(?:ой|ая|ое|ие|ую)|так(?:ой|ая|ое|ие|ую)|котор\w+|типа|вроде|кажется|примерно|наверн\w+|про|насч[её]т|связан\w*|относ\w*|"
                    r"назыв\w*|назван\w*|имен\w*|где-?то|что-?то|какой-?то|сво[йяеи]\w*|мо[йяеи]х?|моего|моей|наш\w{0,2}|меня|тебя|номер\w{0,2}|год[ау]?|г|ещ[её]|потом|теперь|сейчас|пуст\w*|нет|не|то|тот|та|те|мне|ты|я|он|она|уже|можешь|можно|просто|сколько|почему|зачем|напис\w*|говорится|говорилось")
FRESH = re.compile(r"последн\w*|свеж\w*|недавн\w*|нов(?:ый|ая|ое|ую|ейш\w*)|latest|newest")
VERSION = re.compile(r"верси\w*")
# Always starts the next request / may start it
HARD = re.compile(r"\s*(?:\n+|;|(?:[,.]\s*)?(?:\b[аи]\s+)?\b(?:потом|затем|после этого|а также|также|и ещ[её]|плюс)\b[,:]?|(?:^|\s)\d\)\s)\s*", re.I)
SOFT = re.compile(r"(,\s+|\.\s+|\s+и\s+|\s+а\s+|\s+and\s+|\s+ещ[её]\s+)", re.I)
FILE = re.compile(r"[^\s\"'«»,;/]+\.(?=[a-z])([a-z0-9]{2,5})\b(?!\.\w)", re.I)
TOKEN = re.compile(r"[A-Za-z]\d+\b|[A-Za-zА-Яа-яЁё]+(?:-то)?|\d+")


@dataclass
class Ask:
    text: str
    words: list[str] = field(default_factory=list)  # what to look for
    weak: list[str] = field(default_factory=list)  # may be in the name, may be not
    kinds: list[str] = field(default_factory=list)
    place: list[str] = field(default_factory=list)  # «в портфолии»: perhaps the name of a project or a folder
    fresh: bool = False
    file: str = ""  # a whole file name, as it is written on the disk


def types(kinds: list[str]) -> set[str]:
    """File types of the named kinds. «Документ Word» is a Word file: the narrower word wins."""
    sets = [TYPES[k] for k in kinds if TYPES[k]]
    return (set.intersection(*sets) or set.union(*sets)) if sets else set()


def understand(text: str) -> Ask:
    out, before, small = Ask(text.strip()), "", []
    if m := FILE.search(text):
        out.file = m[0].lower()
        if not any(r.fullmatch(m[1]) for r in SAID.values()):  # «photo.png»: the type is not a word to look for
            text = text[: m.start(1)] + " " + text[m.end(1) :]
    tokens = TOKEN.findall(re.sub(r"\b(?:п[ао]у?в?э?[ую]?эр|power)[\s-]*(?:поинт\w*|point)|\bп[ао]вер[\s-]*п[оу]инт\w*", "powerpoint", text, flags=re.I))
    for n, raw in enumerate(tokens):
        w = raw.lower()
        kind = next((k for k, r in SAID.items() if r.fullmatch(w)), "")
        if kind == "папка" and before in ("в", "из", "во"):
            kind = ""  # «в папке договоры»: the folder is where to look, not what to find
            before = "в"
            continue
        if kind and KINDS[kind][2] > 0.5 or kind == "папка":  # a loose word in the middle of a phrase is just a word: «путь к папке данных»
            if len(out.words) > len(out.place) and n + 1 < len(tokens):
                kind = ""
        if kind:
            out.kinds.append(kind) if kind not in out.kinds else None
            if kind in IN_NAME:
                out.weak.append(w)
        elif FRESH.fullmatch(w):
            out.fresh = True
            small.append(w)
        elif COMMAND.fullmatch(w) or FILLER.fullmatch(w) or VERSION.fullmatch(w):
            small.append(w)
        elif w not in STOP or w.isdigit():
            if w.isdigit() or len(w) > 1:
                out.words.append(w)
                if before in ("в", "во", "из", "проект", "проекте", "проекта"):
                    out.place.append(w)
        elif before in ("в", "во", "из"):
            continue
        before = w
    if not out.words and not out.kinds:  # only small words: then they are what to look for
        out.words = [w for w in small if stem(w) and not COMMAND.fullmatch(w)]
    return out


def title(text: str) -> str:
    """«потом найди мне договор аренды» is shown as «Договор аренды»."""
    if m := FILE.search(text):
        return m[0]
    for w in TOKEN.finditer(text):
        if not (w[0].lower() in STOP or COMMAND.fullmatch(w[0].lower()) or re.fullmatch(r"мне|потом|затем|ещё|еще|также|then|me", w[0].lower())):
            return text[w.start()].upper() + text[w.start() + 1 :].strip(" ,.;")
    return text.strip()


def starts(text: str) -> bool:
    """Does this piece begin like a request of its own: «найди …», «эксель с …»."""
    words = [w.lower() for w in TOKEN.findall(text)]
    while words and (words[0] in STOP or FILLER.fullmatch(words[0])) and not COMMAND.fullmatch(words[0]):
        words.pop(0)
    return bool(words) and bool(COMMAND.fullmatch(words[0]) or any(r.fullmatch(words[0]) for r in SAID.values()))


def split(text: str, apart=None, most: int = 8) -> list[Ask]:
    """Cut a line into requests. `apart(a, b, listed)` says whether two pieces are about different files."""
    out: list[Ask] = []
    for chunk in HARD.split(text):
        if not chunk or not chunk.strip():
            continue
        bits = SOFT.split(chunk)
        now = bits[0]
        for sep, piece in zip(bits[1::2], bits[2::2]):
            a, b = understand(now), understand(piece)
            first = TOKEN.findall(piece.lower())[:2]
            joined = any(re.fullmatch(r"где|котор\w+|что|чтобы|если|когда", w) for w in first)
            full = lambda x: x.file or x.words and (x.kinds or any(not w.isdigit() for w in x.words))
            if not joined and full(a) and full(b) and (starts(piece) or a.file and b.file or (apart and len(bits) < 2 * most and apart(a, b, sep.strip() in (",", ".")))):
                out.append(a)
                now = piece
            else:
                now += sep + piece
        a = understand(now)
        if a.words or a.kinds or a.file:
            out.append(a)
    return out[:most]
