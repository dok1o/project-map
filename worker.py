"""Reads project files. Runs inside the Windows container (see projmap/sandbox.py)."""
from __future__ import annotations

import base64
import json
import os
import sys
import time

from projmap import docs, pack, preview, scanner, search

TTL = 15
STARS = 260  # files drawn on the map, largest first
EMPTY = scanner.Index.closed()
IMAGES = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".gif": "gif", ".webp": "webp", ".svg": "svg+xml", ".bmp": "bmp"}
VIEW, PDF = 200_000, 30_000_000  # characters of a text and bytes of a PDF shown on the page
_cache: dict[str, tuple[float, scanner.Index]] = {}


def _index(p: dict, seconds: float = 1.0) -> scanner.Index:
    """The index of one folder. A large folder is read in parts, so the app never waits long."""
    if _access(p.get("path")) != "ok":
        _cache.pop(p.get("path"), None)
        return EMPTY  # checked every time, so closing access works at once
    at, ix = _cache.get(p["path"], (0.0, None))
    if ix is None:
        ix, at = scanner.Index(p["path"], p.get("exclude", [])), time.monotonic()
    elif time.monotonic() - at > TTL:
        ix.refresh()
        at = time.monotonic()
    ix.read(seconds)
    _cache[p["path"]] = (at, ix)
    return ix


def _file(ix: scanner.Index, path: str) -> dict:
    """Only files from the index can be shown: never hidden, private or outside the folder."""
    if path not in ix.at:
        raise ValueError("Файл не найден. Возможно, его переместили или удалили.")
    return ix.files[ix.at[path]]


def _view(ix: scanner.Index, path: str) -> dict:
    f, ext = _file(ix, path), os.path.splitext(path)[1].lower()
    out = dict(path=path, size=f["size"], mtime=f["mtime"], text="", image="", symbols=[], cut=False)
    if f["cloud"]:
        return dict(out, note="Файл лежит в облаке OneDrive. Откройте его, и Windows загрузит его на этот ПК.")
    if ext in IMAGES and f["size"] < 4_000_000:
        return dict(out, image=f"data:image/{IMAGES[ext]};base64," + base64.b64encode((ix.root / path).read_bytes()).decode())
    if ext == ".pdf" and f["size"] < PDF:
        return dict(out, pdf=True)
    if ext in preview.KINDS and f["size"] < docs.MAX_FILE:
        try:
            return dict(out, paper=preview.build(ix.root / path))
        except preview.Refused as e:
            return dict(out, note=str(e))
        except Exception:  # an unusual document is still shown as text
            pass
    if not docs.readable(ext, f["size"]) and not (f["size"] < 100_000 and b"\0" not in (ix.root / path).read_bytes()):
        return dict(out, note="Этот файл нельзя показать здесь. Откройте его в программе.")
    try:
        text = ix.text(path)
    except Exception as e:
        return dict(out, note=str(e) if isinstance(e, preview.Refused) else "Файл не читается: он повреждён или защищён паролем. Попробуйте открыть его в программе.")
    symbols = [dict(line=s["line"], name=s["name"] + s["sig"]) for s in scanner.outline(path, text)]
    return dict(out, text=pack.redact(text[:VIEW]), cut=len(text) > VIEW, symbols=symbols[:300], note="" if text.strip() else "В файле нет текста.")


def _bytes(ix: scanner.Index, path: str, part: str) -> dict:
    """A PDF, or a picture inside a document, for the page to show."""
    f, file = _file(ix, path), ix.root / path
    if part:
        kind, data = preview.picture(file, part)
        return dict(type="image/" + kind, data=base64.b64encode(data).decode())
    if file.suffix.lower() != ".pdf" or f["size"] >= PDF or not (data := file.read_bytes()).startswith(b"%PDF"):
        raise ValueError("Этот файл нельзя показать здесь. Откройте его в программе.")
    return dict(type="application/pdf", data=base64.b64encode(data).decode())


def _list(ix: scanner.Index, folder: str) -> dict:
    """One level of a folder."""
    dirs, files = {}, []
    for f in ix.live():
        if f["path"].startswith(folder):
            name, _, rest = f["path"][len(folder):].partition("/")
            if rest:
                dirs[name] = dirs.get(name, 0) + 1
            else:
                files.append(dict(path=f["path"], size=f["size"], mtime=f["mtime"]))
    return dict(dirs=sorted(dirs.items(), key=lambda d: d[0].lower()), files=sorted(files, key=lambda f: f["path"].lower()))


def _access(path: str | None) -> str:
    if not path:
        return "none"
    try:
        os.scandir(path).close()
        return "ok"
    except PermissionError:
        return "denied"
    except OSError:
        return "missing"


def handle(op: str, a: dict):
    if op == "summary":
        ix = _index(a["project"], 0.08)  # the first screen must not wait, "watch" reads the rest
        return dict(access=_access(a["project"].get("path")), env=sorted(ix.env), integrations=ix.integrations, dirs=ix.dirs,
                    files=len(ix.at), ready=round(ix.ready(), 2), more=ix.more, symbols=sum(f["names"] for f in ix.live()),
                    stars=[[f["path"], f["lines"]] for f in sorted((f for f in ix.live() if f["lines"]), key=lambda f: -f["lines"])[:STARS]])
    if op == "search":
        return search.run([(p["id"], _index(p, 0.3)) for p in a["projects"]], a["task"], a["typing"], names={p["id"]: p["name"] for p in a["projects"]}, here=a.get("here"))
    if op == "known":
        ix = _index(a["project"])
        return dict(path=a["path"]) if ix is not EMPTY and a["path"].rstrip("/") in ix.names.at else dict(path=_file(ix, a["path"])["path"])
    if op == "watch":  # what changed since the last call, and how much is read
        changed, ready = [], []
        for p in a["projects"]:
            if p.get("path") in _cache:
                _cache[p["path"]] = (0.0, _cache[p["path"]][1])  # look at the disk now
            ix = _index(p, 0.5)
            changed += [dict(id=p["id"], path=x) for x in ix.news()]
            ready.append(ix.ready())
        return dict(changed=changed[:50], ready=round(min(ready, default=1), 2))
    if op == "recent":
        every = [dict(id=p["id"], path=f["path"], size=f["size"], mtime=f["mtime"]) for p in a["projects"] for f in _index(p, 0.3).live()]
        return sorted(every, key=lambda f: -f["mtime"])[:40]
    if op == "list":
        return _list(_index(a["project"]), a["folder"])
    if op == "view":
        return _view(_index(a["project"]), a["path"])
    if op == "bytes":
        return _bytes(_index(a["project"]), a["path"], a["part"])
    if op == "about":
        return search.about(_index(a["project"]))
    if op == "pack":
        return pack.build(a["project"], _index(a["project"]), a["card"], a["task"], a["target"], a["extra"])
    if op == "review":
        return pack.review(a["project"], a["card"], a["branch"])
    raise ValueError("Неизвестная команда")


def main() -> None:
    for line in sys.stdin.buffer:
        try:
            a = json.loads(line)
            out = dict(ok=handle(a.pop("op"), a))
        except Exception as e:  # one bad file must not stop the reader
            out = dict(error=str(e) if isinstance(e, ValueError) else f"Не удалось прочитать проект ({type(e).__name__})")
        sys.stdout.buffer.write(json.dumps(out).encode() + b"\n")
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
