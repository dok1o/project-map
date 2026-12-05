"""How a document looks: Word pages, Excel sheets, PowerPoint slides.

The result is plain data: texts, sizes and colors. The page draws it itself, so nothing inside a document can run.
"""
from __future__ import annotations

import colorsys
import csv
import datetime
import io
import posixpath
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from projmap import old
from projmap.old import Refused

MAX_PART, MAX_PICTURE = 12_000_000, 10_000_000
BLOCKS, ROWS, COLS, CELLS, SLIDES = 1200, 400, 60, 30_000, 150
KINDS = {".docx": "word", ".docm": "word", ".xlsx": "excel", ".xlsm": "excel", ".csv": "excel", ".pptx": "slides", ".ppsx": "slides", ".odp": "slides", ".doc": "word", ".xls": "excel", ".ppt": "slides"}
PICTURES = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".gif": "gif", ".bmp": "bmp", ".webp": "webp", ".svg": "svg+xml"}


class Book:
    """The parts of an office file."""

    def __init__(self, path: Path):
        self.zip = zipfile.ZipFile(path)
        self.names = set(self.zip.namelist())

    def __enter__(self): return self
    def __exit__(self, *_): self.zip.close()

    def raw(self, name: str, most: int = MAX_PART) -> bytes:
        with self.zip.open(name) as f:
            data = f.read(most + 1)
        if len(data) > most:
            raise Refused("Документ слишком большой, чтобы показать его здесь. Откройте его в программе.")
        return data

    def xml(self, name: str) -> ET.Element:
        """A part as a tree with short names. Missing parts are empty."""
        if name not in self.names:
            return ET.Element("none")
        data = self.raw(name)
        if b"<!DOCTYPE" in data[:2000] or b"<!ENTITY" in data[:2000]:
            raise Refused("Документ повреждён")  # office programs never write these
        root = ET.fromstring(data)
        for e in root.iter():
            e.tag = e.tag.rpartition("}")[2] if isinstance(e.tag, str) else ""
            if e.attrib:
                e.attrib = {("r:" if "relationships" in k else "") + k.rpartition("}")[2]: v for k, v in e.attrib.items()}
        return root

    def links(self, name: str) -> dict[str, str]:
        """What a part points to: id -> name of another part."""
        base, file = posixpath.split(name)
        return {r.get("Id"): posixpath.normpath(posixpath.join(base, r.get("Target", "")) if r.get("Target", "")[:1] != "/" else r.get("Target")[1:])
                for r in self.xml(f"{base}/_rels/{file}.rels" if base else f"_rels/{file}.rels") if r.get("TargetMode") != "External"}


def build(path: Path) -> dict:
    ext = path.suffix.lower()
    kind = KINDS[ext]
    if ext == ".csv":
        return dict(kind=kind, sheets=[_csv(path)])
    if ext == ".doc":
        pages = old.word(path).split("\f")
        return dict(kind=kind, plain=True, cut=False, blocks=[b for n, page in enumerate(pages) for b in [dict(k="page")] * bool(n) + [dict(k="p", r=[[x, {}]] if x else []) for x in page.strip("\n").split("\n")]][:BLOCKS])
    if ext == ".xls":
        show = lambda c: c[:500] if isinstance(c, str) else [_number(repr(c[0]), c[1] if isinstance(c[1], str) else BUILT_IN.get(c[1], "General"), False), dict(a="right")]
        return dict(kind=kind, sheets=[dict(name=n, rows=[[show(c) for c in r[:COLS]] for r in rows[:ROWS]], widths=[], merges=[], total=len(rows)) for n, rows in old.excel(path)])
    if ext == ".ppt":
        return _plain(old.slides(path))
    with Book(path) as book:
        if ext == ".odp":
            return _plain([[t for p in page.iter() if p.tag in ("p", "h") and (t := "".join(p.itertext()).strip())] for page in book.xml("content.xml").iter("page")])
        return dict(kind=kind, **{"word": _word, "excel": _excel, "slides": _slides}[kind](book))


def _plain(slides: list[list[str]]) -> dict:
    """Slides of which only the texts are known."""
    out = []
    for s in slides[:SLIDES]:
        lines = [x for t in s[1:] for x in t.split("\n") if x.strip()]
        size = max(9, min(20, 300 // max(1, len(lines) + sum(len(x) // 60 for x in lines))))
        out.append(dict(bg=dict(c="#ffffff"), s=[dict(x=6, y=6, w=88, h=18, v="center", title=1, p=[dict(r=[[s[0] if s else "", dict(z=30, c="#1f2937", b=1)]])]),
                                                 dict(x=6, y=26, w=88, h=68, p=[dict(r=[[x, dict(z=size, c="#374151")]], gap=4) for x in lines])]))
    return dict(kind="slides", plain=True, w=720, h=540, slides=out, total=len(slides))


def picture(path: Path, part: str) -> tuple[str, bytes]:
    """A picture inside a document: (type, bytes)."""
    with Book(path) as book:
        kind = PICTURES.get(posixpath.splitext(part)[1].lower())
        if part not in book.names or not kind:
            raise Refused("Картинка не найдена")
        return kind, book.raw(part, MAX_PICTURE)


def _on(e: ET.Element | None) -> bool | None:
    return None if e is None else e.get("val", "1") not in ("0", "false", "off", "none")


# Word

def _word(book: Book) -> dict:
    main = next((n for n in book.links("").values() if re.fullmatch(r"word/document\d*\.xml", n)), "word/document.xml")
    links, body = book.links(main), book.xml(main).find("body")
    raw = {s.get("styleId"): s for s in book.xml("word/styles.xml").iter("style")}
    lists, counts, styles = _lists(book.xml("word/numbering.xml")), {}, {}
    base = _run_style(book.xml("word/styles.xml").find("docDefaults/rPrDefault/rPr"))

    def style(i: str | None) -> dict:
        """Look of a named style with everything it is based on."""
        if i not in styles:
            s = raw.get(i)
            if s is None:
                return dict(run=base, align="", level=0, num=None)
            styles[i] = dict(run=base, align="", level=0, num=None)  # stops a circle of styles
            up, p = style((s.find("basedOn").get("val") if s.find("basedOn") is not None else None)), s.find("pPr")
            name = (s.find("name").get("val") if s.find("name") is not None else "").lower()
            m = re.fullmatch(r"(?:heading|заголовок) (\d)", name)
            styles[i] = dict(run={**up["run"], **_run_style(s.find("rPr"))}, align=_align(p) or up["align"], level=int(m[1]) if m else 1 if name in ("title", "название") else up["level"],
                             num=_num(p) or up["num"])
        return styles[i]

    blocks: list[dict] = []
    state = dict(cut=False)

    def runs(node: ET.Element, look: dict, out: list) -> None:
        for e in node:
            if e.tag == "r":
                own, pics = {**look, **_run_style(e.find("rPr"))}, []
                if own.pop("hide", False):
                    continue
                text = ""
                for x in e:
                    if x.tag == "t":
                        text += x.text or ""
                    elif x.tag == "tab":
                        text += "\t"
                    elif x.tag == "br":
                        if x.get("type") == "page":
                            out.append(None)
                        else:
                            text += "\n"
                    elif x.tag == "lastRenderedPageBreak":
                        if text:
                            out.append([text, own])
                            text = ""
                        out.append(None)
                    elif x.tag == "noBreakHyphen":
                        text += "‑"
                    elif x.tag in ("drawing", "pict", "object", "AlternateContent"):
                        pics.append(x)
                if text:
                    out.append([text, own])
                for x in pics:
                    blips = [(b.get("r:embed") or b.get("r:id")) for b in x.iter() if b.tag in ("blip", "imagedata")][:1]
                    size = next(x.iter("extent"), None)
                    if blips and (part := links.get(blips[0])):
                        out.append(dict(pic=part, w=int(size.get("cx", 0)) // 9525 if size is not None else 0))
                    boxes = next((b for b in x.iter("txbxContent")), None)  # text in a frame
                    if boxes is not None:
                        for p in boxes.iter("p"):
                            runs(p, look, out)
                            out.append(["\n", {}])
            elif e.tag in ("hyperlink", "ins", "smartTag", "fldSimple", "sdt", "sdtContent", "dir", "bdo"):
                runs(e, look, out)
            elif e.tag in ("oMath", "oMathPara"):
                out.append(["".join(t.text or "" for t in e.iter("t")), dict(look, i=1)])

    def paragraph(p: ET.Element) -> list[dict]:
        pr = p.find("pPr")
        look = style(pr.find("pStyle").get("val") if pr is not None and pr.find("pStyle") is not None else "Normal")
        found: list = []
        runs(p, look["run"], found)
        block = dict(k="p", r=[])
        if look["level"]:
            block["h"] = min(look["level"], 4)
        if a := _align(pr) or look["align"]:
            block["a"] = a
        ind = pr.find("ind") if pr is not None else None
        num = _num(pr) or look["num"]
        if num and num[0] != "0" and num[0] in lists:
            level, levels = num[1], lists[num[0]]
            seen = counts.setdefault(levels["id"], {})
            seen[level] = seen.get(level, levels[level][2] - 1 if level in levels else 0) + 1
            for deeper in [x for x in seen if x > level]:
                del seen[deeper]
            block["n"], block["in"] = _label(levels, seen, level), level + 1
        elif ind is not None:
            left = int(re.match(r"-?\d*", ind.get("left") or ind.get("start") or "0")[0] or 0)
            if left > 200:
                block["in"] = min(6, round(left / 500, 1))
        out = [block]
        for r in found:  # a page break cuts the paragraph
            if r is None:
                if block["r"] or len(out) > 1 or blocks:
                    block = dict(block, r=[])
                    block.pop("n", None)
                    out += [dict(k="page"), block]
            elif isinstance(r, dict) or not block["r"] or not isinstance(block["r"][-1], list) or block["r"][-1][1] != r[1]:
                block["r"].append(r)
            else:
                block["r"][-1] = [block["r"][-1][0] + r[0], r[1]]
        return out

    def table(t: ET.Element, deep: int) -> dict:
        rows, above = [], {}
        for tr in t.iter("tr") if deep else t.findall("tr") + t.findall("sdt/sdtContent/tr"):
            row, col = [], 0
            for tc in tr.findall("tc") + tr.findall("sdt/sdtContent/tc"):
                pr = tc.find("tcPr")
                get = lambda n: pr.find(n) if pr is not None else None
                span = int(get("gridSpan").get("val", 1)) if get("gridSpan") is not None else 1
                merge = get("vMerge")
                if merge is not None and merge.get("val") != "restart" and col in above:
                    above[col]["down"] = above[col].get("down", 1) + 1
                else:
                    cell = dict(b=walk(tc, deep + 1))
                    if span > 1:
                        cell["span"] = span
                    if get("shd") is not None and re.fullmatch(r"[0-9A-Fa-f]{6}", get("shd").get("fill", "")):
                        cell["c"] = "#" + get("shd").get("fill")
                    row.append(cell)
                    above[col] = cell
                col += span
            rows.append(row)
            if len(rows) > ROWS:
                state["cut"] = True
                break
        plain = t.find("tblPr/tblBorders")
        return dict(k="table", rows=rows, bare=plain is not None and all(b.get("val") in ("nil", "none") for b in plain))

    def walk(node: ET.Element, deep: int = 0) -> list[dict]:
        out: list[dict] = [] if deep else blocks
        for e in node:
            if len(out) > BLOCKS:
                state["cut"] = True
                break
            if e.tag == "p":
                out += paragraph(e)
            elif e.tag == "tbl" and deep < 4:
                out.append(table(e, deep))
            elif e.tag in ("sdt", "sdtContent", "ins", "customXml"):
                got = walk(e, max(1, deep))
                out += got
        return out

    if body is not None:
        walk(body)
    size = body.find("sectPr/pgSz") if body is not None else None
    return dict(blocks=blocks, cut=state["cut"], wide=size is not None and int(size.get("w", 0)) > int(size.get("h", 1)))


def _run_style(pr: ET.Element | None) -> dict:
    out: dict = {}
    if pr is None:
        return out
    for e in pr:
        if e.tag in ("b", "i", "strike"):
            out[{"strike": "s"}.get(e.tag, e.tag)] = int(_on(e))
        elif e.tag == "u":
            out["u"] = int(e.get("val") != "none")
        elif e.tag == "vanish" and _on(e):
            out["hide"] = True
        elif e.tag == "sz" and (e.get("val") or "").isdigit():
            out["z"] = int(e.get("val")) / 2
        elif e.tag == "color" and re.fullmatch(r"[0-9A-Fa-f]{6}", e.get("val", "")):
            out["c"] = "#" + e.get("val")
        elif e.tag == "highlight" and e.get("val") not in (None, "none"):
            out["m"] = 1
        elif e.tag == "vertAlign" and e.get("val") in ("superscript", "subscript"):
            out["v"] = e.get("val")[:3]
        elif e.tag == "caps" and _on(e):
            out["up"] = 1
    return out


def _align(pr: ET.Element | None) -> str:
    jc = pr.find("jc") if pr is not None else None
    return {"center": "center", "right": "right", "end": "right", "both": "justify"}.get(jc.get("val"), "") if jc is not None else ""


def _num(pr: ET.Element | None) -> tuple[str, int] | None:
    n = pr.find("numPr") if pr is not None else None
    if n is None or n.find("numId") is None:
        return None
    return n.find("numId").get("val"), int(n.find("ilvl").get("val", 0)) if n.find("ilvl") is not None else 0


def _lists(root: ET.Element) -> dict:
    kinds = {}
    for a in root.findall("abstractNum"):
        kinds[a.get("abstractNumId")] = {int(lv.get("ilvl", 0)): tuple((lv.find(t).get("val", d) if lv.find(t) is not None else d) for t, d in (("numFmt", "decimal"), ("lvlText", "%1."))) + (int(lv.find("start").get("val", 1)) if lv.find("start") is not None else 1,)
                                         for lv in a.findall("lvl")}
    return {n.get("numId"): dict(kinds.get(n.find("abstractNumId").get("val"), {}), id=n.find("abstractNumId").get("val")) for n in root.findall("num") if n.find("abstractNumId") is not None}


def _count(n: int, kind: str) -> str:
    if kind in ("lowerLetter", "upperLetter"):
        s = chr(97 + (n - 1) % 26)
    elif kind in ("lowerRoman", "upperRoman"):
        s = ""
        for v, r in ((100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
            s += r * (n // v)
            n %= v
    else:
        return str(n)
    return s.upper() if kind.startswith("upper") else s


def _label(levels: dict, seen: dict, level: int) -> str:
    kind, text, _ = levels.get(level, ("bullet", "", 1))
    if kind in ("bullet", "none"):
        return "•" if kind == "bullet" else ""
    return re.sub(r"%(\d)", lambda m: _count(seen.get(int(m[1]) - 1, 1), levels.get(int(m[1]) - 1, ("decimal",))[0]), text)


# Excel

def _column(ref: str) -> int:
    n = 0
    for c in ref:
        if not c.isalpha():
            break
        n = n * 26 + ord(c.upper()) - 64
    return n - 1


def _csv(path: Path) -> dict:
    from projmap import docs
    text = docs.text(path)[:2_000_000]
    first = text.partition("\n")[0]
    rows = list(csv.reader(io.StringIO(text), delimiter=max(";,\t|", key=first.count)))
    return dict(name=path.stem, rows=[[c[:300] for c in r[:COLS]] for r in rows[:ROWS]], widths=[], merges=[], total=len(rows), looks=[])


BUILT_IN = {1: "0", 2: "0.00", 3: "#,##0", 4: "#,##0.00", 9: "0%", 10: "0.00%", 14: "dd.mm.yyyy", 15: "d-mmm-yy", 16: "d-mmm", 17: "mmm-yy", 18: "h:mm", 19: "h:mm", 20: "h:mm", 21: "h:mm:ss", 22: "dd.mm.yyyy h:mm", 37: "#,##0", 38: "#,##0", 39: "#,##0.00", 40: "#,##0.00", 45: "mm:ss"}


def _number(v: str, fmt: str, old: bool) -> str:
    """A number the way Excel shows it."""
    try:
        x = float(v)
    except ValueError:
        return v
    part = fmt.split(";")[0]
    bare = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]|_.|\*.', "", part).lower()
    if re.search(r"[dy]|m(?!.*0)|h", bare) and "general" not in bare:
        try:
            t = datetime.datetime(1904, 1, 1) if old else datetime.datetime(1899, 12, 30)
            t += datetime.timedelta(seconds=round(x * 86400))
        except OverflowError:
            return v
        date, clock = re.search(r"[dy]", bare) or "mmm" in bare, "h" in bare
        return " ".join(s for s in (t.strftime("%d.%m.%Y") if date else "", t.strftime("%H:%M:%S" if "s" in bare else "%H:%M") if clock else "") if s) or t.strftime("%d.%m.%Y")
    if not re.search(r"[0#]", bare):
        return str(int(x)) if x == int(x) and abs(x) < 1e15 else f"{x:.10g}".replace(".", ",")
    if "%" in bare:
        x *= 100
    digits = len((re.search(r"[.]([0#?]+)", bare) or ["", ""])[1])
    s = f"{x:,.{digits}f}".replace(",", " " if "," in bare.split(".")[0] or re.search(r"# ##|# ##", bare) else "").replace(".", ",")
    sign = "".join(re.findall(r'"([^"]*)"|\[\$([^\]-]*)', part)[-1]) if re.search(r'"[^"]*"|\[\$', part) else "".join(c for c in bare if c in "$€₽₸£")
    before = bool(sign) and bool(re.match(r'\s*(?:"|\[\$|[$€₽₸£])', part))
    return (sign + " " * (len(sign) > 1 and sign[-1:] != " ") if before else "") + s + ("%" if "%" in bare else "") + ("" if before or not sign else ("" if sign[0] == " " else " ") + sign)


def _excel(book: Book) -> dict:
    main = next((n for n in book.links("").values() if re.fullmatch(r"xl/workbook\d*\.xml", n)), "xl/workbook.xml")
    root, links = book.xml(main), book.links(main)
    old = any(p.get("date1904") in ("1", "true") for p in root.iter("workbookPr"))
    shared = ["".join(t.text or "" for t in si.iter("t")) if si.find("rPh") is None else "".join(t.text or "" for t in si.findall("t") + si.findall("r/t")) for si in book.xml("xl/sharedStrings.xml")]
    styles, theme = book.xml("xl/styles.xml"), _theme(book, "xl/theme/theme1.xml")
    codes = {int(n.get("numFmtId", 0)): n.get("formatCode", "") for n in styles.iter("numFmt")}
    fonts, fills = list(styles.find("fonts") or []), list(styles.find("fills") or [])

    def color(e: ET.Element | None) -> str:
        if e is None:
            return ""
        if e.get("rgb"):
            return "#" + e.get("rgb")[-6:]
        if e.get("theme"):
            names = ("lt1", "dk1", "lt2", "dk2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6")
            c, tint = theme["colors"].get(names[min(9, int(e.get("theme")))], "#000000"), float(e.get("tint", 0))
            return _light(c, 1 + tint if tint < 0 else 1 - tint, max(0.0, tint)) if tint else c
        return ""

    looks, formats = [], []
    for xf in styles.find("cellXfs") if styles.find("cellXfs") is not None else []:
        n, look = int(xf.get("numFmtId", 0)), {}
        formats.append(codes.get(n) or BUILT_IN.get(n, "General"))
        f = fonts[int(xf.get("fontId", 0))] if int(xf.get("fontId", 0)) < len(fonts) else None
        if f is not None:
            if _on(f.find("b")):
                look["b"] = 1
            if _on(f.find("i")):
                look["i"] = 1
            if (c := color(f.find("color"))) and c != "#000000":
                look["c"] = c
        fill = fills[int(xf.get("fillId", 0))].find("patternFill") if int(xf.get("fillId", 0)) < len(fills) else None
        if fill is not None and fill.get("patternType") == "solid" and (c := color(fill.find("fgColor"))):
            look["f"] = c
        a = xf.find("alignment")
        if a is not None and a.get("horizontal") in ("center", "right", "left"):
            look["a"] = a.get("horizontal")
        looks.append(look)
    sheets, cells = [], 0
    for s in root.iter("sheet"):
        part = links.get(s.get("r:id"))
        if s.get("state", "visible") != "visible" or part not in book.names or "worksheets/" not in part:
            continue
        sheet = dict(name=s.get("name", ""), rows=[], widths=[], merges=[], total=0)
        sheets.append(sheet)
        if cells > CELLS:
            sheet["later"] = True
            continue
        try:
            xml = book.xml(part)
        except ValueError:
            sheet["later"] = True
            continue
        for c in xml.iter("col"):
            for n in range(int(c.get("min", 1)) - 1, min(COLS, int(c.get("max", 1)))):
                while len(sheet["widths"]) <= n:
                    sheet["widths"].append(0)
                sheet["widths"][n] = -1 if c.get("hidden") in ("1", "true") else round(float(c.get("width", 9)) * 7 + 5)
        for row in xml.iter("row"):
            r = int(row.get("r", len(sheet["rows"]) + 1)) - 1
            sheet["total"] = r + 1
            if r >= ROWS:
                continue
            line: list = []
            for i, c in enumerate(row.findall("c")):
                n = _column(c.get("r", "")) if c.get("r") else i
                if not 0 <= n < COLS:
                    continue
                kind, v, look = c.get("t", "n"), c.find("v"), int(c.get("s", 0))
                text = v.text or "" if v is not None else ""
                if kind == "s":
                    text = shared[int(text)] if text.isdigit() and int(text) < len(shared) else ""
                elif kind == "inlineStr":
                    text = "".join(t.text or "" for t in c.iter("t"))
                elif kind == "b":
                    text = "ИСТИНА" if text == "1" else "ЛОЖЬ"
                elif kind == "n" and text:
                    text = _number(text, formats[look] if look < len(formats) else "General", old)
                own = dict(looks[look]) if look < len(looks) else {}
                if kind == "n" and text:
                    own.setdefault("a", "right")
                if text or "f" in own:
                    while len(line) <= n:
                        line.append("")
                    line[n] = [text[:500], own] if own else text[:500]
                    cells += 1
            while len(sheet["rows"]) < r:
                sheet["rows"].append([])
            sheet["rows"].append(line)
        for m in xml.iter("mergeCell"):
            a, _, b = m.get("ref", "").partition(":")
            ra, rb = (int(re.sub(r"\D", "", x) or 0) - 1 for x in (a, b or a))
            if 0 <= ra < ROWS:
                sheet["merges"].append([ra, _column(a), min(rb, ROWS - 1), min(_column(b or a), COLS - 1)])
        while sheet["rows"] and not sheet["rows"][-1]:
            sheet["rows"].pop()
    return dict(sheets=sheets)


# PowerPoint

def _theme(book: Book, part: str) -> dict:
    root, colors = book.xml(part), {}
    scheme = next(root.iter("clrScheme"), None)
    for e in scheme if scheme is not None else []:
        for c in e:
            colors[e.tag] = "#" + (c.get("lastClr") or c.get("val") or "000000")[-6:]
    fonts = [next((x.get("typeface", "") for x in f.iter("latin")), "") for t in ("majorFont", "minorFont") for f in root.iter(t)]
    fill = next(root.iter("bgFillStyleLst"), None)
    return dict(colors=colors, fonts=(fonts + ["", ""])[:2], fills=list(fill) if fill is not None else [], links=book.links(part))


def _light(c: str, mod: float, off: float = 0.0, hue: float = 1.0) -> str:
    h, l, s = colorsys.rgb_to_hls(*(int(c[i : i + 2], 16) / 255 for i in (1, 3, 5)))
    return "#" + "".join(f"{round(x * 255):02x}" for x in colorsys.hls_to_rgb(h * hue % 1, min(1, max(0, l * mod + off)), s))


class Deck:
    """Colors and placeholders of one slide with its layout and master."""

    def __init__(self, book: Book, parts: list[str]):
        self.parts = [(p, book.xml(p), book.links(p)) for p in parts]
        master = self.parts[-1]
        self.theme = _theme(book, next((x for x in master[2].values() if "/theme/" in x), ""))
        m = master[1].find("clrMap")
        self.map = dict(m.attrib) if m is not None else {}
        for _, x, _ in self.parts[:-1]:
            if (o := x.find("clrMapOvr/overrideClrMapping")) is not None:
                self.map = dict(o.attrib)
                break

    def color(self, e: ET.Element | None, own: str = "") -> str:
        """The color of an element that holds one: solidFill, gs, bgRef and others."""
        if e is None:
            return ""
        for c in e:
            if c.tag == "schemeClr":
                v = c.get("val", "")
                out = own if v == "phClr" else self.theme["colors"].get(self.map.get(v, v), "")
            elif c.tag in ("srgbClr", "sysClr"):
                out = "#" + (c.get("lastClr") or c.get("val") or "000000")[-6:]
            elif c.tag == "prstClr":
                out = {"white": "#ffffff", "black": "#000000", "red": "#ff0000", "green": "#008000", "blue": "#0000ff", "yellow": "#ffff00", "gray": "#808080"}.get(c.get("val"), "#808080")
            else:
                continue
            if not re.fullmatch(r"#[0-9A-Fa-f]{6}", out or ""):
                return ""
            val = {x.tag: int(x.get("val", 100000)) / 100000 for x in c if (x.get("val") or "").lstrip("-").isdigit()}
            if "shade" in val:
                out = "#" + "".join(f"{round(int(out[i : i + 2], 16) * val['shade'] ** 0.6):02x}" for i in (1, 3, 5))
            if "tint" in val:
                out = "#" + "".join(f"{round(255 - (255 - int(out[i : i + 2], 16)) * val['tint']):02x}" for i in (1, 3, 5))
            if val.keys() & {"lumMod", "lumOff", "hueMod"}:
                out = _light(out, val.get("lumMod", 1), val.get("lumOff", 0), val.get("hueMod", 1))
            return out + (f"{round(val['alpha'] * 255):02x}" if val.get("alpha", 1) < 1 else "")
        return ""

    def fill(self, pr: ET.Element | None, links: dict, own: str = "") -> dict | None:
        """{c: color} or {g: gradient} or {pic: part}. Empty for «no fill», None when nothing is said."""
        for e in pr if pr is not None else []:
            if e.tag == "noFill":
                return {}
            if e.tag == "solidFill":
                return dict(c=self.color(e, own))
            if e.tag == "gradFill":
                stops = [(int(g.get("pos", 0)) / 1000, self.color(g, own)) for g in e.iter("gs")]
                lin = e.find("lin")
                stops = [f"{c} {p:g}%" for p, c in sorted(stops) if c]
                if (to := e.find("path/fillToRect")) is not None and len(stops) > 1:  # from a point to the edges
                    x, y = ((int(to.get(a, 0)) + 100000 - int(to.get(b, 0))) / 2000 for a, b in ("lr", "tb"))
                    return dict(g=f"radial-gradient(farthest-corner at {x:g}% {y:g}%, {', '.join(stops)})")
                return dict(g=f"linear-gradient({int(lin.get('ang', 0)) / 60000 + 90 if lin is not None else 135:g}deg, {', '.join(stops)})") if len(stops) > 1 else {}
            if e.tag == "blipFill" and e.find("blip") is not None and links.get(e.find("blip").get("r:embed")):
                out, two = dict(pic=links[e.find("blip").get("r:embed")]), e.find("blip/duotone")
                if two is not None and len(two) == 2 and all(c := [self.color([x], own) for x in two]):  # a gray picture painted with two colors
                    out["duo"] = c
                return out
            if e.tag == "pattFill":
                return dict(c=self.color(e.find("bgClr"), own))
        return None

    def holder(self, sp: ET.Element) -> list[ET.Element]:
        """The same placeholder in the layout and in the master, nearest first."""
        ph = sp.find("nvSpPr/nvPr/ph")
        if ph is None:
            ph = sp.find("nvPicPr/nvPr/ph")
        if ph is None:
            return []
        kind, idx, out = ph.get("type", "body"), ph.get("idx"), []
        for _, x, _ in self.parts[1:]:
            best = None
            for other in x.iter("sp"):
                o = other.find("nvSpPr/nvPr/ph")
                if o is None:
                    continue
                t = o.get("type", "body")
                same = t == kind or {t, kind} in ({"title", "ctrTitle"}, {"body", "subTitle"}, {"body", "obj"})
                if idx and o.get("idx") == idx and x is not self.parts[-1][1]:
                    best = other
                    break
                if same and best is None:
                    best = other
            if best is not None:
                out.append(best)
        return out


def _box(x: ET.Element | None) -> list[float] | None:
    if x is None or x.find("off") is None or x.find("ext") is None:
        return None
    return [int(x.find("off").get("x", 0)), int(x.find("off").get("y", 0)), int(x.find("ext").get("cx", 0)), int(x.find("ext").get("cy", 0))]


def _slides(book: Book) -> dict:
    main = next((n for n in book.links("").values() if re.fullmatch(r"ppt/presentation\d*\.xml", n)), "ppt/presentation.xml")
    root, links = book.xml(main), book.links(main)
    size = root.find("sldSz")
    w, h = (int(size.get("cx", 9144000)), int(size.get("cy", 6858000))) if size is not None else (9144000, 6858000)
    parts = [links.get(s.get("r:id")) for s in root.iter("sldId")]
    parts = [p for p in parts if p in book.names]
    defaults = root.find("defaultTextStyle")
    out = []
    for p in parts[:SLIDES]:
        up = next((x for x in book.links(p).values() if "/slideLayouts/" in x), "")
        top = next((x for x in book.links(up).values() if "/slideMasters/" in x), "") if up else ""
        try:
            out.append(_slide(Deck(book, [p] + [x for x in (up, top) if x]), w, h, defaults, book))
        except (ET.ParseError, KeyError, TypeError, AttributeError):  # one odd slide must not hide the rest
            out.append(dict(bg={}, s=[], bad=True))
    return dict(w=w / 12700, h=h / 12700, slides=out, total=len(parts))


def _slide(deck: Deck, w: int, h: int, defaults: ET.Element | None, book: Book) -> dict:
    bg: dict = dict(c=deck.theme["colors"].get(deck.map.get("bg1", "lt1"), "#ffffff"))
    for _, x, links in deck.parts:
        b = x.find("cSld/bg")
        if b is None:
            continue
        if b.find("bgPr") is not None:
            bg = deck.fill(b.find("bgPr"), links) or bg
        elif (ref := b.find("bgRef")) is not None:
            n, c = int(ref.get("idx", 1001)) - 1001, deck.color(ref)
            kept = deck.theme["fills"]
            bg = (deck.fill([kept[n]], deck.theme["links"], c) if 0 <= n < len(kept) else None) or (dict(c=c) if c else bg)
        break
    shapes: list[dict] = []
    show = [deck.parts[0]]
    if deck.parts[0][1].get("showMasterSp") != "0" and len(deck.parts) > 1:
        show.insert(0, deck.parts[1])
        if deck.parts[1][1].get("showMasterSp") != "0" and len(deck.parts) > 2:
            show.insert(0, deck.parts[2])
    for part in show:
        tree = part[1].find("cSld/spTree")
        if tree is not None:
            _shapes(deck, tree, part, shapes, (1, 1, 0, 0), (w, h), defaults, part is deck.parts[0], book)
    return dict(bg=bg, s=shapes)


def _shapes(deck: Deck, tree, part, out: list, move: tuple, page: tuple, defaults, own: bool, book: Book) -> None:
    for e in tree:
        if len(out) > 400:
            return
        if e.tag == "AlternateContent":
            inner = e.find("Fallback") if e.find("Fallback") is not None and len(e.find("Fallback")) else e.find("Choice")
            _shapes(deck, inner if inner is not None else [], part, out, move, page, defaults, own, book)
            continue
        if e.tag == "grpSp":
            x = e.find("grpSpPr/xfrm")
            box, inner = _box(x), None
            if box and x.find("chOff") is not None and x.find("chExt") is not None:
                inner = [int(x.find("chOff").get("x", 0)), int(x.find("chOff").get("y", 0)), int(x.find("chExt").get("cx", 0)) or 1, int(x.find("chExt").get("cy", 0)) or 1]
            m = move
            if box and inner:
                kx, ky = box[2] / inner[2], box[3] / inner[3]
                m = (move[0] * kx, move[1] * ky, move[2] + move[0] * (box[0] - inner[0] * kx), move[3] + move[1] * (box[1] - inner[1] * ky))
            _shapes(deck, e, part, out, m, page, defaults, own, book)
            continue
        if e.tag not in ("sp", "pic", "graphicFrame", "cxnSp"):
            continue
        ph = next(e.iter("ph"), None)
        if not own and ph is not None:
            continue  # an empty frame of the layout
        hidden = next(e.iter("cNvPr"), None)
        if hidden is not None and hidden.get("hidden") in ("1", "true"):
            continue
        pr, above = e.find("spPr"), deck.holder(e)
        x = e.find("xfrm") if e.tag == "graphicFrame" else pr.find("xfrm") if pr is not None else None
        box = _box(x) or next((b for b in (_box(a.find("spPr/xfrm")) for a in above) if b), None)
        if not box:
            continue
        s: dict = dict(x=round((box[0] * move[0] + move[2]) / page[0] * 100, 2), y=round((box[1] * move[1] + move[3]) / page[1] * 100, 2), w=round(box[2] * move[0] / page[0] * 100, 2), h=round(box[3] * move[1] / page[1] * 100, 2))
        if x is not None and x.get("rot"):
            s["rot"] = round(int(x.get("rot")) / 60000, 1)
        if x is not None and (x.get("flipH") == "1" or x.get("flipV") == "1"):
            s["flip"] = [-1 if x.get("flipH") == "1" else 1, -1 if x.get("flipV") == "1" else 1]
        if e.tag == "graphicFrame":
            data = e.find("graphic/graphicData")
            t = data.find("tbl") if data is not None else None
            if t is not None:
                styled = t.find("tblPr") is not None and t.find("tblPr").get("firstRow") == "1" and deck.theme["colors"].get("accent1", "")
                ink = deck.theme["colors"].get("dk1", "") if styled else ""  # the usual table style is light on any slide
                s["table"] = [[dict(span=int(c.get("gridSpan", 1)), down=int(c.get("rowSpan", 1)), f=(deck.fill(c.find("tcPr"), part[2]) or {}).get("c", ""), p=_text(deck, c.find("txBody"), [], "other", defaults, ink)[0]) for c in r.findall("tc") if c.get("hMerge") != "1" and c.get("vMerge") != "1"] for r in t.findall("tr")]
                s["cols"] = [int(g.get("w", 1)) for g in t.iter("gridCol")]
                s["styled"] = styled
            else:
                chart = next((c.get("r:id") for c in data.iter("chart")), None) if data is not None else None
                made = _chart(book, part[2].get(chart, ""), deck) if chart else None
                s.update(chart=made) if made else s.update(note="Диаграмма" if chart else "Схема", p=_diagram(book, part[2], data))
            out.append(s)
            continue
        if e.tag == "pic":
            blip = next(e.iter("blip"), None)
            s["pic"] = part[2].get(blip.get("r:embed"), "") if blip is not None else ""
            crop = e.find("blipFill/srcRect")
            if crop is not None and crop.attrib:
                s["crop"] = [int(crop.get(k, 0)) / 1000 for k in "ltrb"]
        shape = next((g.get("prst") for p in [pr] + [a.find("spPr") for a in above] if p is not None for g in p.findall("prstGeom")), "rect")
        fill = deck.fill(pr, part[2])
        style = e.find("style")
        for a in above:
            fill = fill if fill is not None else deck.fill(a.find("spPr"), part[2])
        if fill is None and style is not None and style.find("fillRef") is not None and style.find("fillRef").get("idx") != "0":
            fill = dict(c=deck.color(style.find("fillRef")))
        if fill:
            s["f"] = fill
        line = pr.find("ln") if pr is not None else None
        if line is not None and line.find("noFill") is None and (c := deck.color(line.find("solidFill"))):
            s["l"] = [c, round(int(line.get("w", 9525)) / 12700, 2)]
        elif line is None or line.find("noFill") is None:
            ref = style.find("lnRef") if style is not None else None
            if ref is not None and ref.get("idx") != "0" and (c := deck.color(ref)):
                s["l"] = [c, round(int(line.get("w", 9525)) / 12700, 2) if line is not None else 0.75]
        if e.tag == "cxnSp" or shape == "line":
            s["line"] = 1
        elif shape in ("ellipse", "roundRect") or shape.startswith(("round", "flowChartTerminator", "flowChartConnector")):
            s["round"] = 50 if shape in ("ellipse", "flowChartConnector") else 12
        elif pr is not None and pr.find("custGeom") is not None:
            s["path"] = _path(pr.find("custGeom"))
        elif shape in POINTS:
            s["clip"] = POINTS[shape]
        body = e.find("txBody")
        if body is not None and any(t.text for t in body.iter("t")):
            kind = ph.get("type", "body") if ph is not None else "other"
            s["p"], look = _text(deck, body, above, kind, defaults, deck.color(style.find("fontRef")) if style is not None else "")
            s.update(look)
            if ph is not None and kind in ("title", "ctrTitle"):
                s["title"] = 1
        if any(k in s for k in ("p", "f", "l", "pic")):
            out.append(s)


POINTS = {"triangle": "50% 0,100% 100%,0 100%", "rtTriangle": "0 0,100% 100%,0 100%", "diamond": "50% 0,100% 50%,50% 100%,0 50%", "rightArrow": "0 25%,65% 25%,65% 0,100% 50%,65% 100%,65% 75%,0 75%", "leftArrow": "100% 25%,35% 25%,35% 0,0 50%,35% 100%,35% 75%,100% 75%",
          "downArrow": "25% 0,25% 65%,0 65%,50% 100%,100% 65%,75% 65%,75% 0", "upArrow": "25% 100%,25% 35%,0 35%,50% 0,100% 35%,75% 35%,75% 100%", "chevron": "0 0,75% 0,100% 50%,75% 100%,0 100%,25% 50%", "homePlate": "0 0,80% 0,100% 50%,80% 100%,0 100%",
          "parallelogram": "20% 0,100% 0,80% 100%,0 100%", "hexagon": "20% 0,80% 0,100% 50%,80% 100%,20% 100%,0 50%", "trapezoid": "20% 0,80% 0,100% 100%,0 100%", "pentagon": "50% 0,100% 38%,82% 100%,18% 100%,0 38%"}


def _path(g: ET.Element) -> dict | None:
    """A free shape as drawing commands."""
    d, w, h = "", 1, 1
    for p in g.iter("path"):
        w, h = int(p.get("w", 0)) or w, int(p.get("h", 0)) or h
        for c in p:
            pts = " ".join(f"{q.get('x')} {q.get('y')}" for q in c.findall("pt") if re.fullmatch(r"-?\d+", q.get("x", "")) and re.fullmatch(r"-?\d+", q.get("y", "")))
            if c.tag == "close":
                d += "Z"
            elif pts and c.tag in ("moveTo", "lnTo", "cubicBezTo", "quadBezTo"):
                d += {"moveTo": "M", "lnTo": "L", "cubicBezTo": "C", "quadBezTo": "Q"}[c.tag] + pts
        if len(d) > 60_000:
            return None
    return dict(d=d, w=w, h=h) if d else None


def _text(deck: Deck, body: ET.Element | None, above: list, kind: str, defaults, ink: str = "") -> tuple[list, dict]:
    """Paragraphs of a shape: [{r: [[text, look]], a: align, n: bullet, in: level}], and how they stand in it."""
    if body is None:
        return [], {}
    master = deck.parts[-1][1].find("txStyles")
    group = master.find({"title": "titleStyle", "ctrTitle": "titleStyle", "other": "otherStyle"}.get(kind, "bodyStyle")) if master is not None else None
    chain = [x for x in [body.find("lstStyle"), *(a.find("txBody/lstStyle") for a in above), group, defaults if kind == "other" else None] if x is not None]
    frames = [x for x in [body.find("bodyPr"), *(a.find("txBody/bodyPr") for a in above)] if x is not None]
    look: dict = {}
    anchor = next((f.get("anchor") for f in frames if f.get("anchor")), "t")
    if anchor != "t":
        look["v"] = "center" if anchor == "ctr" else "end"
    auto = frames[0].find("normAutofit") if frames else None
    scale = int(auto.get("fontScale", 100000)) / 100000 if auto is not None else 1
    look["pad"] = [round(int(next((f.get(k) for f in frames if f.get(k)), d)) / 12700, 1) for k, d in (("tIns", 45720), ("rIns", 91440), ("bIns", 45720), ("lIns", 91440))]
    if next((f.get("vert") for f in frames if f.get("vert")), "horz") in ("vert", "vert270"):
        look["turn"] = 1
    out, counts = [], {}
    for p in body.findall("p"):
        pr = p.find("pPr")
        level = int(pr.get("lvl", 0)) if pr is not None else 0
        steps = [x for x in [pr, *(c.find(f"lvl{level + 1}pPr") for c in chain)] if x is not None]
        marks = [x.find("defRPr") for x in steps if x.find("defRPr") is not None]
        item: dict = dict(r=[])
        align = next((s.get("algn") for s in steps if s.get("algn")), "l")
        if align != "l":
            item["a"] = {"ctr": "center", "r": "right", "just": "justify"}.get(align, "left")
        bullet = next((b for s in steps for b in s if b.tag in ("buNone", "buChar", "buAutoNum", "buBlip")), None)
        texts = [r for r in p if r.tag in ("r", "fld", "br")]
        if bullet is not None and bullet.tag != "buNone" and any(r.tag != "br" for r in texts):
            counts[level] = counts.get(level, int(bullet.get("startAt", 1)) - 1) + 1
            item["n"] = f"{counts[level]}." if bullet.tag == "buAutoNum" else bullet.get("char", "•") if ord(bullet.get("char", "•")[0]) < 0xE000 and bullet.get("char", "•") not in "§ØüqvwlnuoÜ" else "•"
            font = next((s.find("buFont").get("typeface", "") for s in steps if s.find("buFont") is not None), "")
            if bullet.tag == "buChar" and font == "Wingdings 3":
                item["n"] = "►"
            if c := next((c for s in steps if (c := deck.color(s.find("buClr")))), ""):
                item["nc"] = c
        left, first_ = (next((int(s.get(k)) for s in steps if re.fullmatch(r"-?\d+", s.get(k, ""))), 0) / 12700 for k in ("marL", "indent"))
        if left or first_:
            item["m"] = [round(left, 1), round(first_, 1)]
        space = next((s.find("lnSpc/spcPct") for s in steps if s.find("lnSpc/spcPct") is not None), None)
        if space is not None:
            item["lh"] = round(int(re.sub(r"\D", "", space.get("val", "100000")) or 100000) / 100000 * (1 if int(re.sub(r"\D", "", space.get("val", "100000")) or 0) > 1000 else 1000), 2)
        gap = next((s.find("spcBef") for s in steps if s.find("spcBef") is not None), None)
        if gap is not None and len(gap):
            item["gap"] = round(int(re.sub(r"\D", "", gap[0].get("val", "0")) or 0) / (100 if gap[0].tag == "spcPts" else 100000), 2) * (1 if gap[0].tag == "spcPts" else 18)
        for r in texts:
            if r.tag == "br":
                item["r"].append(["\n", {}])
                continue
            own = r.find("rPr")
            looks = [x for x in [own, *marks] if x is not None]
            first = lambda k, d=None: next((x.get(k) for x in looks if x.get(k) is not None), d)
            one: dict = dict(z=round(int(first("sz", 1800)) / 100 * scale, 1))
            for k in ("b", "i"):
                if first(k) in ("1", "true"):
                    one[k] = 1
            if first("u", "none") != "none":
                one["u"] = 1
            if first("cap") == "all":
                one["up"] = 1
            color = next((c for c in (deck.color(own.find("solidFill") if own is not None else None), ink, *(deck.color(x.find("solidFill")) for x in marks)) if c), "") or deck.theme["colors"].get(deck.map.get("tx1", "dk1"), "#000000")
            one["c"] = color
            font = next((x.find("latin").get("typeface", "") for x in looks if x.find("latin") is not None), "+mn-lt")
            font = deck.theme["fonts"][0 if font.startswith("+mj") else 1] if font[:1] == "+" else font
            if font:
                one["ff"] = re.sub(r"[^\w \-]", "", font)[:40]
            item["r"].append(["".join(t.text or "" for t in r.iter("t")), one])
        if not item["r"]:
            end = p.find("endParaRPr")
            item["e"] = round(int((end.get("sz") if end is not None else None) or next((m.get("sz") for m in marks if m.get("sz")), 1800)) / 100 * scale, 1)
        out.append(item)
    return out, look


def _diagram(book: Book, links: dict, data: ET.Element | None) -> list:
    """Words of a SmartArt picture, one per line."""
    ref = next((e.get("r:dm") for e in data.iter("relIds")), None) if data is not None else None
    if not ref or ref not in links:
        return []
    words = ["".join(t.text or "" for t in pt.iter("t")) for pt in book.xml(links[ref]).iter("pt")]
    return [dict(r=[[w, dict(z=16)]], a="center") for w in words if w.strip()][:20]


def _chart(book: Book, part: str, deck: Deck) -> dict | None:
    """Numbers of a chart: {kind, names, rows: [{name, values, c}]}."""
    root = book.xml(part)
    plot = next((e for e in root.iter() if e.tag in ("barChart", "bar3DChart", "lineChart", "line3DChart", "pieChart", "pie3DChart", "doughnutChart", "areaChart")), None)
    if plot is None:
        return None
    kind = "pie" if "pie" in plot.tag or "dough" in plot.tag else "line" if "line" in plot.tag or "area" in plot.tag else "bar"
    rows, names = [], []
    colors = [deck.theme["colors"].get(f"accent{i}", c) for i, c in enumerate(("#4472c4", "#ed7d31", "#a5a5a5", "#ffc000", "#5b9bd5", "#70ad47"), 1)]

    def points(e: ET.Element | None) -> list[str]:
        got = {int(p.get("idx", 0)): (p.find("v").text or "") for p in e.iter("pt") if p.find("v") is not None} if e is not None else {}
        return [got.get(i, "") for i in range(min(40, max(got, default=-1) + 1))]

    for n, ser in enumerate(plot.findall("ser")[:8]):
        names = names or points(ser.find("cat"))
        values = []
        for v in points(ser.find("val")):
            try:
                values.append(round(float(v), 4))
            except ValueError:
                values.append(0)
        rows.append(dict(name=" ".join(points(ser.find("tx"))), v=values, c=deck.color(ser.find("spPr/solidFill")) or colors[n % 6]))
    side = plot.find("barDir")
    title = root.find("chart/title")
    return dict(kind=kind, side=side is not None and side.get("val") == "bar", names=names, rows=rows, title="".join(t.text or "" for t in title.iter("t")) if title is not None else "",
                colors=colors) if rows else None
