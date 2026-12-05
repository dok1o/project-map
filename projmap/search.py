"""Search in all open folders at once, with short excerpts. No internet and no big AI model.

A request becomes a list of slots, one per word. Each slot holds the word itself, its translations and near spellings.
The numbers in RANK were learned from examples by tools/train.py.
"""
from __future__ import annotations

import difflib
import math
import re
from bisect import bisect_left
from collections import defaultdict

from projmap import docs, scanner
from projmap.ask import KINDS, Ask, split as asks, title, types as types_of
from projmap.names import alike, pieces, sound
from projmap.scanner import Index
from projmap.words import SPLIT, STOP, split, stem, table

RANK = dict(text=1.0, names=0.72, path=3.0, far=0.38, cover=0.39, k=1.92, b=1.0, test=0.15, notes=0.8, near=0.5, cut=0.4)
TEST = re.compile(r"(^|/)(tests?|fixtures|eval|evals)/|(^|/)test_|[._]test\.|\.spec\.")
KEYS_EN, KEYS_RU = "qwertyuiop[]asdfghjkl;'zxcvbnm,.`", "йцукенгшщзхъфывапролджэячсмитьбюё"
LAYOUT = {**dict(zip(KEYS_EN, KEYS_RU)), **dict(zip(KEYS_RU, KEYS_EN))}
PROSE = {".md", ".txt", ".docx", ".pdf", ".odt", ".pptx", ".rst", ".html", ".htm"}


def _known(indexes: list[Index], w: str) -> bool:
    return any(w in f for ix in indexes for f in ix.posts)


def _slot(indexes: list[Index], raw: str, typing: bool = False, rank: dict = RANK) -> dict[str, float]:
    """A word of the request, its translations and, if nobody wrote it like that, near spellings: {word in the files: closeness}."""
    w = stem(raw)
    if not w:
        return {}
    slot = {w: 1.0}
    for other, near in table().get(w, ()):
        slot[other] = max(slot.get(other, 0), near * rank["far"])
    if typing and len(raw) >= 2:  # the word is still being typed
        for p in _starting(indexes, raw[: max(2, min(len(raw), len(w)))]):
            slot.setdefault(p, 0.7)
    if len(raw) > 2 and not any(_known(indexes, x) for x in slot):
        turned = stem(turn(raw))
        near = [turned] if turned and _known(indexes, turned) else _similar(indexes, w)
        slot.update({x: 0.8 for x in near})
    return slot


def turn(raw: str) -> str:
    """The same keys in the other keyboard layout."""
    return "".join(LAYOUT.get(c, c) for c in raw)


def slots(indexes: list[Index], task: str, extra: str = "", typing: bool = False, rank: dict = RANK) -> list[dict[str, float]]:
    """One dict per word of the request."""
    out, words = [], split(task)
    for n, raw in enumerate(words):
        if not stem(raw) or any(stem(raw) in s for s in out):
            continue
        out.append(_slot(indexes, raw, typing and n == len(words) - 1, rank))
    for raw in split(extra):
        if stem(raw) and not any(stem(raw) in s for s in out):
            out.append({stem(raw): 0.5})
    return out


def _vocabulary(ix: Index) -> list[str]:
    if getattr(ix, "_size", None) != (size := sum(map(len, ix.posts))):
        ix._words, ix._size = sorted(set().union(*ix.posts)), size
    return ix._words


def _starting(indexes: list[Index], start: str, limit: int = 12) -> set[str]:
    out: set[str] = set()
    for ix in indexes:
        ws = _vocabulary(ix)
        i = bisect_left(ws, start)
        while i < len(ws) and ws[i].startswith(start) and len(out) < limit * 2:
            out.add(ws[i])
            i += 1
    return out


def _similar(indexes: list[Index], w: str) -> list[str]:
    """Words one or two letters away, for typing mistakes."""
    if len(w) < 4:
        return []
    near = {x for ix in indexes for x in _starting([ix], w[0], 100_000) if abs(len(x) - len(w)) < 2}
    return difflib.get_close_matches(w, near, 3, 0.75)


def rank_files(indexes: list[Index], query: list[dict[str, float]], rank: dict = RANK) -> list[tuple[float, int, int]]:
    """(score, number of the index, number of the file), best first."""
    total = sum(len(ix.at) for ix in indexes) or 1
    average = max(1.0, sum(ix.words for ix in indexes) / total)
    fields = (rank["text"], rank["names"], rank["path"])
    scores: dict[tuple[int, int], float] = defaultdict(float)
    cover: dict[tuple[int, int], float] = defaultdict(float)
    weight = 0.0
    for slot in query:
        best: dict[tuple[int, int], list[float]] = {}
        rarity = 0.0
        for w, near in slot.items():
            df = sum(max(len(p.get(w, ())) for p in ix.posts) for ix in indexes)
            if not df:
                continue
            idf = math.log(1 + total / df)
            rarity = max(rarity, idf * near)
            for a, ix in enumerate(indexes):
                for f, posts in enumerate(ix.posts):
                    for code in posts.get(w, ()):
                        i, n = code >> 8, code & 255
                        if f == 0:
                            n = n / (n + rank["k"] * (1 - rank["b"] + rank["b"] * ix.files[i]["n"] / average))
                        else:
                            n = 1.0
                        row = best.get((a, i)) or best.setdefault((a, i), [0.0, 0.0, 0.0])
                        row[f] = max(row[f], near * idf * n)
        weight += rarity
        for key, row in best.items():
            scores[key] += sum(x * y for x, y in zip(fields, row))
            cover[key] += rarity
    out = []
    for (a, i), s in scores.items():
        path = indexes[a].files[i]["path"]
        if not path:
            continue  # removed since
        s *= (cover[a, i] / weight) ** rank["cover"]
        if TEST.search(path):
            s *= rank["test"]
        elif path.endswith(".md"):
            s *= rank["notes"]
        out.append((s, a, i))
    out.sort(key=lambda x: (-x[0], x[1], x[2]))
    return out


def files(index: Index, task: str, extra: str = "", limit: int = 6) -> list[dict]:
    """Best files of one project for a task: [{file, lines, score, symbols}]."""
    query = slots([index], task, extra)
    found = best([index], query)
    out = []
    for s, _, i, _ in found[:limit]:
        if s < RANK["cut"] * found[0][0]:
            break
        f = index.files[i]
        symbols = []
        if f["lines"]:
            for sym in scanner.outline(f["path"], index.text(f["path"])):
                name, doc = {stem(w) for w in split(sym["name"])}, {stem(w) for w in split(sym["doc"])}
                sc = sum(max([0.0] + [n * (3 * (w in name) + 1.5 * (w in doc)) for w, n in slot.items()]) for slot in query)
                if sc:
                    symbols.append((sc, sym))
            symbols.sort(key=lambda x: -x[0])
        out.append(dict(file=f["path"], lines=f["lines"], score=round(s, 2), symbols=[x for _, x in symbols[:5]]))
    return out


def marks(text: str, words: dict[str, float]) -> list:
    """Cut a line into pieces: plain text, and [text] for the words that match."""
    out, at = [], 0
    for m in SPLIT.finditer(text):
        if words.get(stem(m[0].lower()), 0) > 0.2:
            out += [text[at : m.start()], [m[0]]]
            at = m.end()
    return [x for x in out + [text[at:]] if x]


def excerpts(index: Index, path: str, query: list[dict[str, float]], limit: int = 3) -> tuple[float, list[tuple[float, int, str]]]:
    """How close the words of the request stand in this file (0 to 1), and the lines that answer it: (score, number, text)."""
    prose = docs.Path(path).suffix.lower() in PROSE
    text = index.text(path)
    wanted = {w for slot in query for w in slot}
    raw = {w for w in set(SPLIT.findall(text)) if stem(w.lower()) in wanted}
    if not raw:
        return 0.0, []
    has = re.compile("|".join(sorted(map(re.escape, raw), key=len, reverse=True)))
    found, near = [], 0.0
    for n, line in enumerate(text.split("\n"), 1):
        line = line.strip()
        if len(line) < 3 or not has.search(line):
            continue
        for part in re.split(r"(?<=[.!?])\s+(?=[A-ZА-ЯЁ])", line) if prose and len(line) > 240 else [line]:
            words = {stem(w) for w in split(part[:600])}
            hit = [max([0.0] + [x for w, x in slot.items() if w in words]) for slot in query]
            score = sum(hit)
            near = max(near, score / len(query))
            if score:
                human = prose or re.match(r"(#|//|/?\*|--|\"\"\"|<!--)", part) or re.search(r"[А-Яа-яё]{3}.*\s[А-Яа-яё]{3}", part)
                found.append((score * (1 + sum(h > 0 for h in hit)) / (1 + 0.02 * max(0, len(part) - 160)) * (1.25 if human else 1.0), n, part[:280]))
    found.sort(key=lambda x: (-x[0], x[1]))
    return near, sorted(found[:limit], key=lambda x: x[1])


def best(indexes: list[Index], query: list[dict[str, float]], top: int = 10) -> list[tuple[float, int, int, list]]:
    """Files in order, the first ones read once more: files where the words stand together go up."""
    found, out = rank_files(indexes, query), []
    for s, a, i in found[:top]:
        f, near, lines = indexes[a].files[i], 0.0, []
        if f["lines"]:
            try:
                near, lines = excerpts(indexes[a], f["path"], query)
            except OSError:
                pass
        out.append((s / found[0][0] + RANK["near"] * near, a, i, lines))
    out.sort(key=lambda x: -x[0])
    return out + [(0.0, a, i, []) for _, a, i in found[top:]]


# How much each place of a word is worth: the name itself, a folder above, a heading, the text. The rest are small extras for the order.
PLACE = dict(name=1.0, folder=0.6, names=0.5, text=0.42, exact=0.12, whole=0.33, near=0.6, old=0.93, dir=1.15, weak=0.25, other=0.4, fresh=0.15, cut=0.4)
OLD = re.compile(r"(^|[\W_\d])(копия|copy|черновик|draft|old|стар(ый|ая|ое)|архив|archive|backup|bak)([\W_\d]|$)", re.I)


def _evidence(projects: list[tuple[str, Index]], titles: dict, raw: str, slot: dict[str, float], typing: bool, put: dict) -> dict[tuple[int, int], float]:
    """Where a word was met: {(number of the index, file number * 2, or folder number * 2 + 1): how sure}."""
    out: dict[tuple[int, int], float] = {}
    for a, (pid, ix) in enumerate(projects):
        nm, own = ix.names, {}
        close = nm.match(raw, typing)
        for w, near in slot.items():  # «магазин» for a folder named shop
            if w in nm.posts:
                close[w] = max(close.get(w, 0), near if near > 0.6 else near * 2)
        for w, q in close.items():
            for ref in nm.posts[w]:
                if ref & 1:
                    own[ref >> 1] = max(own.get(ref >> 1, 0), q)
                elif out.get((a, ref), 0) < q * put["name"]:
                    out[a, ref] = q * put["name"]
        if q := titles.get(pid, {}).get(raw):
            own[0] = max(own.get(0, 0), q)
        if own:  # a folder speaks for everything inside it
            down = [0.0] * len(nm.dirs)
            for d in range(len(nm.dirs)):
                above = 0.85 * down[nm.up[d]] if d else 0.0
                mine = own.get(d, 0.0)
                down[d] = max(mine, above)
                if down[d]:
                    out[a, d << 1 | 1] = max(mine * put["name"], above * put["folder"])
                    s = down[d] * put["folder"]
                    for i in nm.inside[d]:
                        if out.get((a, i << 1), 0) < s:
                            out[a, i << 1] = s
        for f, worth in ((0, put["text"]), (1, put["names"])):
            for w, near in slot.items():
                for code in ix.posts[f].get(w, ()):
                    n = code & 255
                    s = near * worth * (1.0 if f else n / (n + 0.6))
                    if out.get((a, code >> 8 << 1), 0) < s:
                        out[a, code >> 8 << 1] = s
    return out


def _rows(projects: list[tuple[str, Index]], titles: dict, ask: Ask, typing: bool, put: dict = PLACE) -> tuple[list, list, float]:
    """Files and folders for one request, best first: (score, coverage by names, index, reference). Also the slots, and how much of the request the first one covers."""
    indexes = [ix for _, ix in projects]
    total = sum(len(ix.at) for ix in indexes) or 1
    home = _home(titles, ask)
    words = [w for w in ask.words if not (w in ask.place and home and any(titles[p].get(w, 0) > 0.75 for p in home))] or ask.words
    query, weights, seen, lost = [], [], [], 0
    for n, raw in enumerate(words + ask.weak):
        last = typing and n == len(words) - 1
        slot = _slot(indexes, raw, last)
        ev = _evidence(projects, titles, raw, slot, last, put)
        if not ev and len(raw) > 2 and (other := turn(raw)) != raw:
            ev = _evidence(projects, titles, other, {}, last, put)
        if not ev:
            lost += n < len(words)
            continue
        top = max(ev.values())
        weight = math.log(1 + total / sum(x > 0.7 * top for x in ev.values()))
        query.append(slot), weights.append(weight * (put["weak"] if n >= len(words) else 1.0)), seen.append(ev)
    for n, (one, two) in enumerate(zip(words, words[1:])):  # «мини апп» is also «миниапп», and «техническое задание» is also «ТЗ»
        if n + 1 >= len(seen):
            break
        short = one[0] + two[0] if min(len(one), len(two)) > 4 else ""
        for a, (_, ix) in enumerate(projects):
            nm = ix.names
            for w in {*nm.joined.get(sound(one + two), ()), *nm.same(sound(one + two)), *({short} & nm.posts.keys() - STOP)}:
                for ref in nm.posts[w]:
                    for ev in seen[n : n + 2]:
                        ev[a, ref] = max(ev.get((a, ref), 0), 0.8 if w == short else 0.95)
    whole = sum(weights) or 1.0
    scores: dict[tuple[int, int], float] = defaultdict(float)
    named: dict[tuple[int, int], float] = defaultdict(float)
    for ev, w in zip(seen, weights):
        for key, s in ev.items():
            scores[key] += s * w / whole
            if s > 0.7 * put["name"]:
                named[key] += w / whole
    text = rank_files(indexes, [q for q in query if q]) if query else []
    for s, a, i in text:
        met = sum(w for ev, w in zip(seen, weights) if ev.get((a, i << 1), 0) > 0.1) / whole
        scores[a, i << 1] += put["whole"] * met * s / text[0][0]
    types, folder = types_of(ask.kinds), "папка" in ask.kinds
    miss = min([KINDS[k][2] for k in ask.kinds if k != "папка"], default=1.0)
    newest = max([f["mtime"] for ix in indexes for f in ix.files[-2000:]], default=0)
    out, tops = [], {}  # tops: folders named like the request
    for (a, ref), s in sorted(scores.items(), key=lambda x: not x[0][1] & 1):  # folders first
        ix, n = indexes[a], ref >> 1
        if ref & 1:
            path, size = ix.names.dirs[n], ix.names.dsize[n]
            s *= (put["dir"] if s > 0.93 else 0.9) * (1.0 if folder or miss > 0.65 else miss)
            s += 0.02 * (not n)
            if not named.get((a, ref)) or (not n and len(projects) < 2):
                continue
        else:
            f = ix.files[n]
            path, size = f["path"], ix.names.size[n]
            if not path:
                continue
            if types and path[path.rfind(".") :].lower() not in types:
                s *= miss
            elif folder and not types:
                s *= KINDS["папка"][2]
            if TEST.search(path) or path.rpartition("/")[2][0] == ".":
                s *= 0.6
            if ask.fresh:
                s += put["fresh"] * max(0.0, 1 - (newest - f["mtime"]) / 5_000_000)
        s += put["exact"] * min(1.0, named.get((a, ref), 0) * len(words) / size)
        if OLD.search(path) and not OLD.search(ask.text):
            s *= put["old"]
        if home and projects[a][0] not in home:
            s *= put["other"]
        if ref & 1:
            if named[a, ref] > 0.85:
                tops[a, n] = s
        elif not named.get((a, ref)) and tops:  # found only by its folder: stands after the folder, and only a few of them
            d, nm = ix.names.home[n], ix.names
            while d and (a, d) not in tops:
                d = nm.up[d]
            if (a, d) in tops:
                s = min(s, tops[a, d] - 0.01 - 0.01 * (not path.lower().endswith("readme.md")))
        out.append((s, named.get((a, ref), 0.0), a, ref))
    out.sort(key=lambda x: (-x[0], x[2], x[3]))
    met = sum(w for ev, w in zip(seen, weights) if out and ev.get(out[0][2:], 0) > 0.25) / whole
    cut = put["cut"] * out[0][0] * max([r[1] for r in out[:5]]) if out else 0
    return [r for r in out if r[0] > cut], query, met * len(seen) / ((len(seen) + lost) or 1)


def _home(titles: dict, ask: Ask) -> set[str]:
    """Projects the request itself points at: «найди в портфолии …»."""
    return {pid for pid, t in titles.items() if any(t.get(w, 0) > 0.75 for w in ask.place)}


def _titles(names: dict[str, str], asks_: list[str]) -> dict[str, dict[str, float]]:
    """Which words of the request sound like the name of a project."""
    out: dict[str, dict[str, float]] = {}
    for pid, name in names.items():
        own = [sound(stem(w) or w) for w in pieces(name)]
        out[pid] = {w: q for w in asks_ if (q := max([alike(sound(stem(w) or w), x) for x in own] + [0.0])) > 0.6}
    return out


def part(projects: list[tuple[str, Index]], titles: dict, ask: Ask, typing: bool = False, limit: int = 30, deep: int = 10) -> dict:
    """The answer to one request: files and folders, the first ones with lines that match."""
    types = types_of(ask.kinds)
    same = [(2.0, 1.0, a, i << 1) for a, (_, ix) in enumerate(projects) for path, i in ix.at.items() if path.rpartition("/")[2].lower() == ask.file] if ask.file else []
    if types and not ask.words and not same:  # «все презентации»: the newest first
        every = [(f, pid) for pid, ix in projects for f in ix.live() if f["path"][f["path"].rfind(".") :].lower() in types]
        every.sort(key=lambda x: -x[0]["mtime"])
        out = [dict(id=pid, path=f["path"], size=f["size"], mtime=f["mtime"], hits=[]) for f, pid in every[:limit]]
        return dict(ask=title(ask.text), files=out, total=len(every), gist=[], sure=True, exact=bool(out), fit=float(bool(out)), missing="" if out else ask.kinds[0], none=not out)
    rows, query, met = _rows(projects, titles, ask, typing)
    if same:
        rows, met = same[:limit] + [r for r in rows if not any(r[2:] == s[2:] for s in same)], 1.0
    words: dict[str, float] = {}
    for slot in query:
        for w, n in slot.items():
            words[w] = max(words.get(w, 0), n)
    first, top = [], max([r[1] for r in rows[:5]], default=0)  # when names do not answer, the text decides
    worth = 0.0 if "папка" in ask.kinds else PLACE["near"] * (1 - top) + 0.2 * top
    for s, named, a, ref in rows[:deep]:
        near, lines, ix = 0.0, [], projects[a][1]
        if not ref & 1 and ix.files[ref >> 1]["lines"]:
            try:
                near, lines = excerpts(ix, ix.files[ref >> 1]["path"], query)
            except OSError:
                pass
        first.append((s + worth * near, named, a, ref, lines))
    first.sort(key=lambda x: -x[0])
    out, lines, opened = [], [], {}
    for place, (s, named, a, ref, hits) in enumerate(first + [(*r, []) for r in rows[deep:]]):
        if len(out) == limit:
            break
        pid, ix = projects[a]
        if ref & 1:
            d = ix.names.dirs[ref >> 1]
            out.append(dict(id=pid, path=d, dir=True, files=ix.names.count(ref >> 1), hits=[]))
            opened[pid, d + "/" if d else ""] = 0
            continue
        f = ix.files[ref >> 1]
        if not named and not hits:  # the folder is already in the list, three of its files are enough
            above = next((k for k in opened if k[0] == pid and f["path"].startswith(k[1])), None)
            if above:
                opened[above] += 1
                if opened[above] > 3:
                    continue
        out.append(dict(id=pid, path=f["path"], size=f["size"], mtime=f["mtime"], hits=[dict(line=n, text=marks(t, words)) for _, n, t in hits]))
        lines += [(x * s, len(out) - 1, n, t) for x, n, t in hits]
    lines.sort(key=lambda x: -x[0])
    gist, used = [], set()
    for x, place, n, t in lines:
        said = frozenset(w for w in map(stem, split(t)) if w)
        if len(said) < 4 or any(len(said & u) > 0.6 * len(said) for u in used):
            continue
        used.add(said)
        gist.append(dict(id=out[place]["id"], path=out[place]["path"], line=n, text=marks(re.sub(r"^[\s#/*\-<!\"|]+|[\s*/\->\"|]+$", "", t), words)))
        if len(gist) == 4:
            break
    kind = lambda f: f["path"][f["path"].rfind(".") :].lower() in types
    missing = bool(types) and not any(kind(f) for f in out[:3])
    if missing and (top < 0.85 or met <= 0.6):  # a Word file was asked for, and nothing is named like it: other files would only confuse
        out, gist = [], []
    return dict(ask=title(ask.text), files=out, total=len(rows) if out else 0, gist=gist, sure=met > 0.6, text=top < 0.5 and bool(gist),
                fit=bool(out) * top * met * (0.5 if missing else 1.0),
                exact=bool(out) and not missing and met > 0.6 and (bool(same) if ask.file else top >= 0.85),
                missing=ask.kinds[0] if missing else "", none=missing and not any(kind(f) for _, ix in projects for f in ix.live()))


def run(projects: list[tuple[str, Index]], task: str, typing: bool = False, limit: int = 30, names: dict[str, str] | None = None, here: str | None = None) -> dict:
    """Search: one answer for each request in the line. With `here` the answer always comes from that project.
    `more` is what other projects have: when nothing in it is named like the request, or when the request names another project."""
    titles = _titles(names or {}, [w.lower() for w in re.findall(r"\w+", task)][:200])

    def apart(a: Ask, b: Ask, listed: bool) -> bool:
        """Two pieces are two requests when each has a file named like it, and no file is named like both.
        In a list after a comma a piece with its own type, «презентацию про …», is a request even when nothing is found."""
        (one, _, met), (two, _, met2) = (_rows(projects, titles, x, False) for x in (a, b))
        good = bool(one) and one[0][1] >= 0.85 and met > 0.6
        if not two or two[0][1] < 0.85 or met2 <= 0.6 or good and one[0][2:] == two[0][2:] or not (good or listed and a.kinds):
            return False
        both, _, met = _rows(projects, titles, Ask(a.text, a.words + b.words), False)
        return max([r[1] for r in both[:5]], default=0) * met < 0.9

    asks_ = asks(task, apart)
    size = (limit if len(asks_) < 2 else 12, 10 if len(asks_) < 3 else 6)

    def answer(x: Ask) -> dict:
        if not here:
            return part(projects, titles, x, typing, *size)
        own, rest = ([p for p in projects if (p[0] == here) == mine] for mine in (True, False))
        out = dict(part(own, titles, x, typing, *size), here=here, more=[])
        said = _home(titles, x) - {here}
        if not rest or out["exact"] and not said:
            return out
        far = part(rest, titles, x, typing, 12, size[1])
        better = far["exact"] or far["fit"] > out["fit"] + 0.15
        if better or said or not out["sure"]:
            out["more"] = far["files"]
            if better and not out["sure"] and out["fit"] < 0.35:  # a few common words in the text are not an answer when a better one is known
                out.update(files=[], gist=[], total=0)
        return dict(out, missing=out["missing"] or far["missing"], none=out["none"] and far["none"])

    return dict(parts=[answer(x) for x in asks_])


def about(ix: Index) -> str:
    """A first description of a project from its own files: what it is and how to start it."""
    out = {"Суть": "", "Запуск": ""}
    readme = sorted((f["path"] for f in ix.live() if re.match(r"readme(\.\w+)?$", f["path"], re.I)), key=len)
    if readme:
        text = ix.text(readme[0])
        for part in re.split(r"\n\s*\n", re.sub(r"```.*?```", "", text, flags=re.S)):
            part = re.sub(r"!?\[([^\]]*)\]\([^)]*\)|<[^>]+>|[*_`]", r"\1", part).strip()
            if len(part) > 25 and part[0] not in "#|-=>":
                out["Суть"] = re.sub(r"\s+", " ", part)[:300]
                break
        if m := re.search(r"```(?:\w*)\n\s*(?:[$>] )?([^\n]+)", text):
            out["Запуск"] = m[1].strip()
    if not out["Запуск"] and (ix.root / "package.json").is_file():
        if m := re.search(r'"(dev|start)"\s*:', (ix.root / "package.json").read_text("utf8", "replace")):
            out["Запуск"] = f"npm run {m[1]}"
    return "\n\n".join(f"## {k}\n\n{v}" for k, v in out.items() if v)
