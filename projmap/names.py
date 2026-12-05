"""Names of files and folders, found even when they are remembered roughly.

People write names the way they hear them. So words are compared by sound: «ватсап», «вотсап» and WhatsApp come out almost the same.
"""
from __future__ import annotations

import re
from array import array
from functools import lru_cache

from projmap.words import stem

WORD = re.compile(r"\d+|[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[А-ЯЁ]+(?![а-яё])|[А-ЯЁ]?[а-яё]+")
CYR = str.maketrans(dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя", ["a", "b", "v", "g", "d", "e", "e", "J", "z", "i", "i", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f", "h", "C", "Q", "X", "X", "", "i", "", "e", "u", "a"])))
# Letters that sound alike get one sign: J is ж/j, Q is ч/ch, X is ш/sh, C is ц/ts.
SOUNDS = [(re.compile(a), b) for a, b in (("tch", "Q"), ("shch|sch(?=[aeiou])|sh", "X"), ("ch", "Q"), ("zh", "J"), ("kh", "h"), ("ph", "f"), ("th", "t"), ("wh", "v"), ("ck", "k"), ("qu", "kv"), ("dg(?=e)|dJ|j", "J"),
                                          ("t[sz]", "C"), ("x", "ks"), ("w", "v"), ("y", "i"), ("c(?=[eiy])", "s"), ("[cq]", "k"), ("tQ", "Q"), ("sQ", "X"), ("ee|ea", "i"), ("oo|iou", "u"), ("ia", "a"), ("iu", "u"), ("io", "o"), (r"(.)\1+", r"\1"))]
ALIKE = {frozenset(p): c for pairs, c in (("ae ao ei eo iu ou au ai oi eu", 0.4), ("bp dt gk zs vf JX CQ Cs Xs XQ gJ zJ gh kh kC", 0.5)) for p in pairs.split()}
BIT = {c: 1 << n for n, c in enumerate("bvgdJzklmnprstfhCQX")}  # vowels are often mixed up, so only consonants count

# Words that name the same thing. Files are often named in the other language.
ALSO = """договор contract agreement контракт|счет invoice bill накладная|резюме cv resume анкета|отчет report отчетность|бюджет budget смета|презентация presentation pitch deck слайды|фото photo img снимок картинка|видео video
расписание schedule график календарь|план plan roadmap|зарплата salary payroll оклад|налог tax|отпуск vacation holiday|клиент client customer заказчик|телеграм telegram tg тг|заметка note записка|пароль password|паспорт passport
билет ticket|дом home house|магазин shop store|сайт site website web|лендинг landing|логотип logo лого|меню menu|цена price прайс|список list перечень|задача task todo|встреча meeting созвон|протокол minutes|диплом diploma thesis вкр
курсовая coursework курсач|реферат essay|лекция lecture конспект|экзамен exam сессия|учеба study|работа work job|перевод translation|письмо letter|заявление application|приказ order|акт act|справка certificate|доверенность poa
страховка insurance полис|квартира apartment flat|машина car авто|игра game|бот bot|оплата payment платеж чек receipt|продажа sales sale|реклама ads advertising|маркетинг marketing|стратегия strategy|инструкция manual guide руководство
тест test|пример example sample образец шаблон template|копия copy|черновик draft|финал final итоговый|архив archive backup бэкап|база database db|здоровье health медицинский врач|музыка music|книга book|рецепт recipe|поездка trip travel
ватсап whatsapp wa|инстаграм instagram ig|кп offer предложение|тз spec brief задание|коммерческий commercial|бронирование запись booking|мониторинг монитор monitor|портфолио portfolio|почта mail email|логин login вход|словарь vocabulary dictionary|материал material|гость guest|свадьба wedding|здание building|чертеж drawing|смета estimate|сотрудник staff employee|обложка cover|сценарий script scenario
первый первая первое 1 q1|второй вторая второе 2 q2|третий третья третье 3 q3|четвертый четвертая четвертое 4 q4|пятый пятая пятое 5|шестой шестая шестое 6|седьмой седьмая седьмое 7|восьмой восьмая восьмое 8"""


@lru_cache(60_000)
def sound(w: str) -> str:
    """How a word sounds, in one alphabet for Russian and English."""
    w = w.lower().translate(CYR)
    for pattern, to in SOUNDS:
        w = pattern.sub(to, w)
    return w


@lru_cache(60_000)
def _mask(s: str) -> int:
    return sum(BIT.get(c, 0) for c in set(s))


def _far(a: str, b: str, most: float) -> float:
    """Cost of turning one sound into the other. Letters that are often mixed up cost less."""
    last, now = None, [float(i) for i in range(len(b) + 1)]
    for i, x in enumerate(a, 1):
        last2, last, now = last, now, [float(i)]
        for j, y in enumerate(b, 1):
            c = last[j - 1] + (0.0 if x == y else ALIKE.get(frozenset((x, y)), 1.0))
            c = min(c, last[j] + 1, now[j - 1] + 1)
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                c = min(c, last2[j - 2] + 0.6)
            now.append(c)
        if min(now) > most:
            return 9.0
    return now[-1]


def _start(a: str, b: str) -> float:
    """One sound begins with the other: «матан» for «матанализ», or only the ending differs."""
    short, more = min(len(a), len(b)), abs(len(a) - len(b))
    if short < 3 or not (a.startswith(b) or b.startswith(a)):
        return 0.0
    if short > 3 and (more < 3 or len(a) == short):
        return 0.62 + 0.33 * short / (short + more)
    return 0.6 if more < 3 and len(a) == short else 0.0


def _most(n: int) -> float:
    """How much a word of n sounds may differ."""
    return 0.0 if n < 3 else (0.4, 0.8, 1.0, 1.4, 1.6, 1.8)[n - 3] if n < 9 else 2.2


def alike(a: str, b: str) -> float:
    """How close two sounds are, 0 to 1. `a` is from the request, `b` from a name."""
    if a == b:
        return 0.97 if len(a) > 2 else 0.6
    if q := _start(a, b):
        return q
    most = _most(min(len(a), len(b)))
    cost = _far(a, b, most) + (0.3 if a[:1] != b[:1] and frozenset((a[:1], b[:1])) not in ALIKE else 0.0)
    return 1 - 1.6 * cost / max(len(a), len(b)) if cost <= most else 0.0


def pieces(name: str) -> list[str]:
    """Words and numbers of a name."""
    return [w.lower().replace("ё", "е") for w in WORD.findall(name)]


@lru_cache(1)
def _also() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for group in re.split(r"[|\n]", ALSO):
        words = {stem(w) or w for w in group.split()}
        for w in words:
            out[w] = out.get(w, set()) | words - {w}
    return out


class Names:
    """Words of the names in one folder. `posts` lists numbers of files (even) and folders (odd) for each word."""

    def __init__(self, files: list[dict]):
        self.files, self.done = files, 0
        self.posts: dict[str, array] = {}
        self.sounds: dict[int, dict[str, tuple[int, set[str]]]] = {}  # length -> sound -> (its consonants, words)
        self.asked: dict[tuple[str, bool], dict[str, float]] = {}  # answers of `match`, until new names come
        self.joined: dict[str, set[str]] = {}  # two words written as one: «чат-бот» is also «чатбот»
        self.dirs, self.up, self.at = [""], [0], {"": 0}
        self.inside: list[array] = [array("I")]  # files of each folder
        self.home, self.size, self.dsize = array("I"), array("B"), array("B", [1])
        self.sync()

    def sync(self) -> None:
        if self.done == len(self.files):
            return
        self.asked.clear()
        for i in range(self.done, len(self.files)):
            path = self.files[i]["path"] or ""
            folder, _, name = path.rpartition("/")
            d = self._folder(folder)
            self.home.append(d)
            self.inside[d].append(i)
            self.size.append(self._add(name.rpartition(".")[0] or name, i << 1))
        self.done = len(self.files)

    def _folder(self, path: str) -> int:
        d = self.at.get(path)
        if d is None:
            above, _, name = path.rpartition("/")
            parent = self._folder(above)
            d = self.at[path] = len(self.dirs)
            self.dirs.append(path)
            self.up.append(parent)
            self.inside.append(array("I"))
            self.dsize.append(self._add(name, d << 1 | 1))
        return d

    def _add(self, name: str, ref: int) -> int:
        words = pieces(name)
        real = [w for w in words if len(w) > 2 and not w.isdigit()]
        new = {"." + "".join(w[0] for w in real[:n]) for n in (2, 3, 4) if len(real) >= n}  # «коммерческое предложение» is also «кп»
        for w in words:
            new.add(x := stem(w) or w)
            if not w.isdigit():
                for s in {sound(x), sound(w)}:
                    self.sounds.setdefault(len(s), {}).setdefault(s, (_mask(s), set()))[1].add(x)
        for one, two in zip(words, words[1:]):
            if not (one.isdigit() and two.isdigit()):
                new.add(one + two)
                self.joined.setdefault(sound(one + two), set()).add(one + two)
        for w in new:
            (self.posts.get(w) or self.posts.setdefault(w, array("I"))).append(ref)
        return min(255, max(1, len(words)))

    def count(self, d: int) -> int:
        """Files in a folder and below it."""
        start = self.dirs[d] + "/" if d else ""
        return sum(len(x) for path, x in zip(self.dirs, self.inside) if (path + "/").startswith(start) or not d)

    def match(self, raw: str, typing: bool = False) -> dict[str, float]:
        """Words of the names that are close to a word of the request."""
        if len(self.asked) > 500:
            self.asked.clear()
        if (raw, typing) not in self.asked:
            self.asked[raw, typing] = self._match(raw, typing)
        return dict(self.asked[raw, typing])

    def _match(self, raw: str, typing: bool) -> dict[str, float]:
        w = stem(raw) or raw
        out = {x: 1.0 for x in (w, raw) if x in self.posts}
        if any(c.isdigit() for c in raw):
            return out
        sounds = {sound(w), sound(raw)} - {""}
        for s in sounds:
            out.update({x: 0.97 if len(s) > 2 else 0.75 for x in self.same(s) if x not in out})
        out.update({x: 0.95 for x in self.joined.get(sound(raw), ()) if x not in out})
        if 1 < len(raw) < 5 and "." + raw in self.posts:
            out["." + raw] = 0.8
        out.update({x: 0.85 for x in _also().get(w, ()) if x in self.posts and x not in out})
        sure = any(q > 0.9 for q in out.values())  # somebody named it just like that: no need to guess
        for s in sounds:
            mask, long = _mask(s), len(s) + 2
            for n, group in self.sounds.items():
                if n < len(s) - 2:
                    continue
                bits = 2 * -int(-_most(min(n, len(s))) // 1)
                for other, (has, words) in group.items():
                    if other.startswith(s) or s.startswith(other):
                        q = max(_start(s, other), 0.8 if typing and len(s) > 1 and n >= len(s) else 0.0) * (0.75 if sure and not typing else 1.0)
                    elif sure or n > long or (has ^ mask).bit_count() > bits:
                        continue
                    else:
                        q = alike(s, other)
                    if q > 0.5:
                        for x in words:
                            out[x] = max(out.get(x, 0), q)
        return out

    def same(self, s: str) -> set[str]:
        """Words that sound exactly like this."""
        return self.sounds.get(len(s), {}).get(s, (0, set()))[1]
