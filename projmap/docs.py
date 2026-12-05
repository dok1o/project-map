"""Plain text from any readable file: code, notes, Word, Excel, PowerPoint (also the old ones), OpenDocument, PDF. Standard library only."""
from __future__ import annotations

import html
import re
import time
import zipfile
import zlib
from pathlib import Path

from projmap import old

CODE = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".sql", ".ps1", ".sh", ".lua", ".luau", ".go", ".rs", ".java", ".cs", ".php",
        ".c", ".h", ".cpp", ".hpp", ".kt", ".swift", ".rb", ".bas", ".vb", ".r", ".vue", ".svelte"}
TEXT = CODE | {".md", ".txt", ".yml", ".yaml", ".toml", ".css", ".scss", ".html", ".htm", ".csv", ".ini", ".cfg", ".rst", ".log", ".srt"}
OFFICE = {".docx": r"word/(document|footnotes)\.xml$", ".pptx": r"ppt/slides/slide\d+\.xml$", ".xlsx": r"xl/worksheets/sheet\d+\.xml$",
          ".odt": r"content\.xml$", ".docm": r"word/document\.xml$", ".xlsm": r"xl/worksheets/sheet\d+\.xml$", ".ppsx": r"ppt/slides/slide\d+\.xml$", ".ods": r"content\.xml$", ".odp": r"content\.xml$"}
OLD = {".doc", ".xls", ".ppt"}
READABLE = TEXT | set(OFFICE) | OLD | {".pdf"}
MAX_TEXT, MAX_FILE, MAX_PDF, MAX_SECONDS = 400_000, 25_000_000, 12_000_000, 2  # characters kept, bytes of a document and of a PDF, time for one PDF
BREAK = re.compile(rb"</(?:w:p|w:tr|a:p|text:p|text:h|row|si|table:table-row)>")


def readable(ext: str, size: int) -> bool:
    return ext in READABLE and size <= (MAX_TEXT if ext in TEXT else MAX_PDF if ext == ".pdf" else MAX_FILE)


def text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in OFFICE:
        return _office(path, OFFICE[ext])
    if ext == ".pdf":
        return _pdf(path.read_bytes())[:MAX_TEXT]
    if ext in OLD:
        return old.text(path)[:MAX_TEXT]
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1251", "replace")  # old Russian Windows files


def _plain(xml: bytes) -> str:
    xml = xml.replace(b"</w:p></w:tc>", b" ").replace(b"</text:p></table:table-cell>", b" ")  # one line per table row
    xml = BREAK.sub(b"\n", xml).replace(b"<w:tab/>", b" ").replace(b"<w:br/>", b"\n")
    t = html.unescape(re.sub(rb"<[^>]*>", b"", xml).decode("utf8", "replace"))
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", t)).strip()


def _office(path: Path, parts: str) -> str:
    out, size, words = [], 0, []
    with zipfile.ZipFile(path) as z:
        def part(n: str) -> bytes:
            with z.open(n) as f:
                return f.read(8 * MAX_TEXT)  # a cap, so a broken archive cannot fill the memory

        def word(m: re.Match) -> bytes:
            return (words[int(m[1])] if int(m[1]) < len(words) else b"") + b"</c>"

        if "xl/sharedStrings.xml" in z.namelist():  # Excel keeps the words apart from the cells
            words = [b"".join(re.findall(rb"<t[^>]*>([^<]*)</t>", si)) for si in re.findall(rb"<si>(.*?)</si>", part("xl/sharedStrings.xml"), re.S)]
        for n in sorted((n for n in z.namelist() if re.search(parts, n)), key=lambda n: (len(n), n)):
            xml = part(n)
            if "worksheets/" in n:
                xml = re.sub(rb'<c [^>]*\bt="s"[^>]*><v>(\d+)</v></c>', word, re.sub(rb"<f[^>]*>[^<]*</f>", b"", xml)).replace(b"</c>", b" ")
            t = _plain(xml)
            out.append(t)
            size += len(t)
            if size > MAX_TEXT:
                break
    return "\n".join(out)[:MAX_TEXT]


# PDF. Covers files saved from Word, browsers and most programs. Scans have no text to read.
OBJ = re.compile(rb"(\d+)\s+0\s+obj\b(.*?)endobj", re.S)
STREAM = re.compile(rb"stream\r?\n(.*?)\r?\n?endstream", re.S)
TOKEN = re.compile(rb"/([^\s/<>\[\]()]+)\s+[\d.-]+\s+Tf|\[((?:[^\[\]()\\]|\\.|\((?:[^()\\]|\\.|\((?:[^()\\]|\\.)*\))*\))*)\]\s*TJ|(\((?:[^()\\]|\\.|\((?:[^()\\]|\\.)*\))*\)|<[0-9A-Fa-f\s]*>)\s*(?:Tj|'|\")|(-?[\d.]+)\s+(-?[\d.]+)\s+T[dD]\b|(T\*|\bTm\b|\bET\b)", re.S)
PIECE = re.compile(rb"\(((?:[^()\\]|\\.|\((?:[^()\\]|\\.)*\))*)\)|<([0-9A-Fa-f\s]*)>|(-?[\d.]+)", re.S)
ESC = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}


def _inflate(body: bytes) -> bytes:
    m = STREAM.search(body)
    if not m:
        return b""
    if b"FlateDecode" not in body[: m.start()]:
        return m[1] if b"/Filter" not in body[: m.start()] else b""
    try:
        return zlib.decompressobj().decompress(m[1], 20_000_000)
    except zlib.error:
        return b""


def _cmap(data: bytes) -> tuple[int, dict[int, str]]:
    """Which letter each code of a font means: (bytes per code, table)."""
    def uni(h: bytes) -> str:
        return bytes.fromhex(h.decode()).decode("utf-16-be", "replace")
    table, width = {}, 1
    for block in re.findall(rb"beginbfchar(.*?)endbfchar", data, re.S):
        for a, b in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            table[int(a, 16)], width = uni(b), max(width, len(a) // 2)
    for block in re.findall(rb"beginbfrange(.*?)endbfrange", data, re.S):
        for a, b, one, many in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(?:<([0-9A-Fa-f]+)>|\[(.*?)\])", block, re.S):
            lo, hi, width = int(a, 16), int(b, 16), max(width, len(a) // 2)
            if one and hi - lo < 65536:
                first = uni(one)
                for i in range(hi - lo + 1):
                    table[lo + i] = first[:-1] + chr(min(ord(first[-1]) + i, 0x10FFFF))
            else:
                for i, h in enumerate(re.findall(rb"<([0-9A-Fa-f]+)>", many)):
                    table[lo + i] = uni(h)
    return width, table


def _pdf(raw: bytes) -> str:
    objs = {int(n): body for n, body in OBJ.findall(raw)}
    for body in list(objs.values()):  # newer files keep small objects packed together
        if b"/ObjStm" in body[:400]:
            data, first = _inflate(body), re.search(rb"/First\s+(\d+)", body)
            if first:
                head, at = data[: int(first[1])].split(), int(first[1])
                pairs = [(int(head[i]), int(head[i + 1])) for i in range(0, len(head) - 1, 2)]
                for (n, off), (_, end) in zip(pairs, pairs[1:] + [(0, len(data) - at)]):
                    objs.setdefault(n, data[at + off : at + end])
    made: dict[int, tuple] = {}

    def fonts(body: bytes) -> dict:
        """The fonts a page names, each page has its own list."""
        out = {}
        ref = re.search(rb"/Resources\s+(\d+)\s+0\s+R", body)
        for part in (body, objs.get(int(ref[1]), b"") if ref else b""):
            for inline, n in re.findall(rb"/Font\s*(?:<<(.*?)>>|(\d+)\s+0\s+R)", part, re.S):
                for name, f in re.findall(rb"/([^\s/<>]+)\s+(\d+)\s+0\s+R", inline or objs.get(int(n or 0), b"")):
                    if int(f) not in made:
                        m = re.search(rb"/ToUnicode\s+(\d+)\s+0\s+R", objs.get(int(f), b""))
                        made[int(f)] = _cmap(_inflate(objs.get(int(m[1]), b""))) if m else (1, {})
                    out.setdefault(name, made[int(f)])
        return out

    pages = []  # (stream number, fonts)
    for n, body in objs.items():
        head = body.partition(b"stream")[0]
        if re.search(rb"/Type\s*/Page\b", head):
            m = re.search(rb"/Contents\s*(?:(\d+)\s+0\s+R|\[(.*?)\])", head, re.S)
            refs = [int(x) for x in re.findall(rb"(\d+)\s+0\s+R", m[2] or m[1] + b" 0 R")] if m else []
            f = fonts(head)
            pages += [(r, f) for r in refs]
        elif re.search(rb"/Subtype\s*/Form\b", head):
            pages.append((n, fonts(head)))
    out, size, stop = [], 0, time.monotonic() + MAX_SECONDS
    for n, f in pages:
        data = _inflate(objs.get(n, b""))
        if b"BT" in data:
            page = _page(data, f)
            out.append(page)
            size += len(page)
        if size > MAX_TEXT or time.monotonic() > stop:
            break
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", "\n".join(out))).strip()


def _page(data: bytes, fonts: dict) -> str:
    out, font = [], (1, {})

    def show(piece: bytes) -> None:
        for text_, hexa, gap in PIECE.findall(piece):
            if gap:
                if float(gap) < -180:
                    out.append(" ")
                continue
            if hexa:
                h = re.sub(rb"\s", b"", hexa)
                code = bytes.fromhex((h + b"0" * (len(h) % 2)).decode())
            else:
                code = re.sub(rb"\\([0-7]{1,3}|.)", lambda m: bytes([int(m[1], 8) & 255]) if m[1].isdigit() else ESC.get(m[1], m[1]), text_, flags=re.S)
            width, table = font
            out.append("".join(table.get(int.from_bytes(code[i : i + width], "big"), "") for i in range(0, len(code), width)) if table else code.decode("cp1251", "replace"))

    for name, many, one, _, dy, line in TOKEN.findall(data):
        if name:
            font = fonts.get(name, (1, {}))
        elif many or one:
            show(many or one)
        elif line or (dy and float(dy)):
            out.append("\n" if line != b"Tm" else " ")
    return "".join(out)
