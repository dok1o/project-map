"""Files of Office 97-2003: .doc, .xls and .ppt. Text and tables only, without the look."""
from __future__ import annotations

import re
from pathlib import Path
from struct import unpack_from as at

END = 0xFFFFFFFE


class Refused(ValueError):
    """Why a document is not shown, in words for the user."""


def streams(path: Path) -> dict[str, bytes]:
    """An old office file is a small disk of its own. Returns its files."""
    raw = path.read_bytes()
    if raw[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise Refused("Документ повреждён")
    size, small, (first, _, limit, mini, _, more, _) = 1 << at("<H", raw, 30)[0], 1 << at("<H", raw, 32)[0], at("<7I", raw, 48)
    sector = lambda n: raw[(n + 1) * size : (n + 2) * size]
    table = list(at("<109I", raw, 76))
    while more < END and len(table) < 1_000_000:
        row = at(f"<{size // 4}I", sector(more))
        table += row[:-1]
        more = row[-1]
    fat: list[int] = []
    for n in table:
        if n < END and len(sector(n)) == size:
            fat += at(f"<{size // 4}I", sector(n))

    def chain(n: int, next_: list[int], part) -> bytes:
        out, seen = [], 0
        while n < END and n < len(next_) and seen <= len(next_):
            out.append(part(n))
            n, seen = next_[n], seen + 1
        return b"".join(out)

    folder = chain(first, fat, sector)
    entries = []
    for i in range(0, len(folder) - 127, 128):
        n = at("<H", folder, i + 64)[0]
        if folder[i + 66] in (2, 5) and 2 <= n <= 64:
            entries.append((folder[i : i + n - 2].decode("utf-16-le", "replace"), folder[i + 66], *at("<II", folder, i + 116)))
    little = next((chain(start, fat, sector) for _, kind, start, _ in entries if kind == 5), b"")
    chains = chain(mini, fat, sector)
    near = list(at(f"<{len(chains) // 4}I", chains)) if chains else []
    return {name: (chain(start, near, lambda n: little[n * small : (n + 1) * small]) if length < limit else chain(start, fat, sector))[:length] for name, kind, start, length in entries if kind == 2}


def word(path: Path) -> str:
    files = streams(path)
    doc = files["WordDocument"]
    if at("<H", doc, 10)[0] & 0x100:
        raise Refused("Документ защищён паролем")
    table = files["1Table" if at("<H", doc, 10)[0] & 0x200 else "0Table"]
    start, length = at("<II", doc, 0x1A2)
    clx, i, out = table[start : start + length], 0, []
    while i < len(clx) and clx[i] == 1:
        i += 3 + at("<H", clx, i + 1)[0]
    size = at("<I", clx, i + 1)[0]
    plc = clx[i + 5 : i + 5 + size]
    n = (size - 4) // 12
    ends = at(f"<{n + 1}I", plc)
    for k in range(n):
        fc, count = at("<I", plc, 4 * (n + 1) + 8 * k + 2)[0], ends[k + 1] - ends[k]
        out.append(doc[(fc & 0x3FFFFFFF) // 2 :][:count].decode("cp1252", "replace") if fc & 0x40000000 else doc[fc : fc + 2 * count].decode("utf-16-le", "replace"))
    text = "".join(out)[: at("<I", doc, 0x4C)[0]]
    text = re.sub(r"\x13[^\x13-\x15]*\x14?|\x15", "", text)  # codes of fields, their result stays
    return re.sub(r"[\x00-\x08\x0e-\x1f]", "", text.replace("\x07\x07", "\n").replace("\x07", " ").replace("\r", "\n").replace("\x0b", "\n").replace("\x0c", "\n\f"))


def slides(path: Path) -> list[list[str]]:
    """Texts of each slide. The first one is usually the title."""
    data = streams(path)["PowerPoint Document"]
    outline: list[list[str]] = []
    boxes: list[list[str]] = []

    def walk(i: int, end: int, into: list[str] | None, kind: str) -> None:
        while i + 8 <= end:
            ver, what, size = at("<HHI", data, i)
            i, stop = i + 8, min(end, i + 8 + size)
            if what == 0x0FF0:  # texts of the outline; number 0 is for slides, the others for masters and notes
                if ver >> 4 == 0:
                    walk(i, stop, None, "outline")
            elif what == 0x03EE:
                boxes.append([])
                walk(i, stop, boxes[-1], "slide")
            elif what == 0x03F3 and kind == "outline":
                outline.append([])
                into = outline[-1]
            elif what in (0x0FA0, 0x0FA8) and into is not None:
                t = data[i:stop].decode("utf-16-le" if what == 0x0FA0 else "latin-1", "replace")
                if t := re.sub(r"[\x00-\x08\x0e-\x1f]", "", t.replace("\r", "\n").replace("\x0b", "\n")).strip():
                    into.append(t)
            elif ver & 15 == 15 and what not in (0x03F8, 0x03F0):
                walk(i, stop, into, kind)
            i = stop

    walk(0, len(data), None, "")
    if len(boxes) > len(outline):  # a file saved many times keeps older copies of its slides first
        boxes = boxes[-len(outline) :] if outline else boxes
    return [a + [t for t in b if t not in a] for a, b in zip(outline, boxes + [[]] * len(outline))] if outline else boxes


def excel(path: Path) -> list[tuple[str, list[list]]]:
    """Sheets: (name, rows). A cell is a text, or (number, its format)."""
    files = streams(path)
    data = files.get("Workbook") or files["Book"]
    names, words, sheets, formats, looks = [], [], [], {}, []
    i, rows, cell = 0, None, None

    def text(buf: bytes, p: int, wide: bool = True) -> str:
        n, flag = at("<HB" if wide else "<BB", buf, p)
        p += 3 if wide else 2
        return buf[p : p + 2 * n].decode("utf-16-le", "replace") if flag & 1 else buf[p : p + n].decode("latin-1")

    def put(r: int, c: int, v) -> None:
        if rows is not None and r < 5000 and c < 256:
            while len(rows) <= r:
                rows.append([])
            while len(rows[r]) <= c:
                rows[r].append("")
            rows[r][c] = v

    def rk(v: int) -> float:
        x = float(v >> 2 if v < 1 << 31 else (v >> 2) - (1 << 30)) if v & 2 else at("<d", b"\0\0\0\0" + (v & 0xFFFFFFFC).to_bytes(4, "little"))[0]
        return x / 100 if v & 1 else x

    while i + 4 <= len(data):
        what, size = at("<HH", data, i)
        b, i = data[i + 4 : i + 4 + size], i + 4 + size
        if what == 0x2F:
            raise Refused("Документ защищён паролем")
        if what == 0x85:
            names.append((text(b, 6, False), b[4] & 3, b[5]))
        elif what == 0x41E:
            formats[at("<H", b)[0]] = text(b, 2)
        elif what == 0xE0:
            looks.append(at("<H", b, 2)[0])
        elif what == 0xFC:
            parts = [b]
            while i + 4 <= len(data) and at("<H", data, i)[0] == 0x3C:
                n = at("<H", data, i + 2)[0]
                parts.append(data[i + 4 : i + 4 + n])
                i += 4 + n
            words = _shared(parts)
        elif what == 0x809:
            rows = None
            if b[2:4] == b"\x10\x00":
                rows = []
                sheets.append(rows)
            elif b[2:4] != b"\x05\x00":
                sheets.append(None)  # a chart or a macro
        elif rows is None or len(b) < 6:
            continue
        else:
            r, c, x = at("<HHH", b)
            if what == 0xFD:
                n = at("<I", b, 6)[0]
                put(r, c, words[n] if n < len(words) else "")
            elif what == 0x203:
                put(r, c, (at("<d", b, 6)[0], x))
            elif what == 0x27E:
                put(r, c, (rk(at("<I", b, 6)[0]), x))
            elif what == 0xBD:
                for k in range((len(b) - 6) // 6):
                    xf, v = at("<HI", b, 4 + 6 * k)
                    put(r, c + k, (rk(v), xf))
            elif what == 0x205 and not b[7]:
                put(r, c, "ИСТИНА" if b[6] else "ЛОЖЬ")
            elif what == 0x204:
                put(r, c, text(b, 6))
            elif what == 6:
                cell = (r, c)
                if b[12:14] != b"\xff\xff":
                    put(r, c, (at("<d", b, 6)[0], x))
                elif b[6] == 1:
                    put(r, c, "ИСТИНА" if b[8] else "ЛОЖЬ")
            elif what == 0x207 and cell:
                put(*cell, text(b, 0))
    out = []
    for (name, hidden, kind), rows in zip(names, sheets):
        if rows is not None and not hidden and not kind:
            out.append((name, [[c if isinstance(c, str) else (c[0], looks[c[1]] if c[1] < len(looks) else 0) for c in r] for r in rows]))
    return [(n, [[c if isinstance(c, str) else (c[0], formats.get(c[1], c[1])) for c in r] for r in rows]) for n, rows in out]


def _shared(parts: list[bytes]) -> list[str]:
    """The table of words. A word may begin in one record and end in the next."""
    out, k, p = [], 0, 8
    total = at("<I", parts[0], 4)[0]

    def need() -> None:
        nonlocal k, p
        while k < len(parts) and p >= len(parts[k]):
            k, p = k + 1, p - len(parts[k])

    while len(out) < total:
        need()
        if k >= len(parts) or p + 3 > len(parts[k]):
            break
        n, flag = at("<HB", parts[k], p)
        p += 3
        runs = ext = 0
        if flag & 8:
            runs, p = at("<H", parts[k], p)[0], p + 2
        if flag & 4:
            ext, p = at("<I", parts[k], p)[0], p + 4
        word, wide = "", flag & 1
        while n and k < len(parts):
            if p >= len(parts[k]):
                k, p = k + 1, 1
                if k >= len(parts):
                    break
                wide = parts[k][0] & 1
            take = min(n, (len(parts[k]) - p) // (2 if wide else 1))
            if not take:
                break
            word += parts[k][p : p + take * (2 if wide else 1)].decode("utf-16-le" if wide else "latin-1", "replace")
            p, n = p + take * (2 if wide else 1), n - take
        p += 4 * runs + ext
        out.append(word)
    return out


def text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".doc":
        return word(path)
    if ext == ".ppt":
        return "\n".join(x for s in slides(path) for x in s)
    return "\n".join(" ".join(c if isinstance(c, str) else f"{c[0]:g}" for c in r) for _, rows in excel(path) for r in rows)
