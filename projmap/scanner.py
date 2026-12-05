"""The search index of one folder: which words are in which files. Never opens .env or key files.

Texts are not kept in memory. A changed file is read again, the rest stays as it is.
"""
from __future__ import annotations

import ast
import os
import re
import time
from array import array
from collections import Counter
from pathlib import Path

from projmap import PRIVATE, docs
from projmap.docs import CODE
from projmap.names import Names
from projmap.words import split, stem

SKIP_DIRS = {"fixtures", "node_modules", "__pycache__", "venv", "site-packages", "dist", "build", "coverage", "out", "$RECYCLE.BIN", "System Volume Information"}
KEEP_HIDDEN = {".github"}
MANIFESTS = {"package.json", "pyproject.toml"}
MAX_FILES = 20_000
JUNCTION, CLOUD = 0xA0000003, 0x401000  # a folder that points elsewhere; a OneDrive file that is not on this PC
ENV_SAMPLES = {".env.example", ".env.sample", ".env.template"}
ENV_USE = re.compile(r"(?:environ(?:\.get)?|getenv|env)\s*[\[(]\s*[\"']([A-Z][A-Z0-9_]{2,})[\"']|process\.env\.([A-Z][A-Z0-9_]{2,})")
NOISE = re.compile(r"\.min\.(js|css)$|\.d\.ts$|^~\$|^(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|uv\.lock|Thumbs\.db|desktop\.ini)$")

# name -> (pattern for env names, pattern for dependencies and code)
INTEGRATIONS = {
    "Telegram": (r"TELEGRAM", None), "Gemini": (r"GEMINI", r"@google/genai|google[.-]genai"), "Groq": (r"GROQ", None),
    "Ollama": (r"OLLAMA", r"\bollama\b"), "Supabase": (r"SUPABASE", r"@supabase/"), "Vercel": (r"VERCEL", None),
    "OpenAI": (r"OPENAI", r"[\"']openai[\"'>=]"), "Claude API": (r"ANTHROPIC", r"@anthropic-ai/sdk"),
    "PostgreSQL": (r"DATABASE_URL|POSTGRES", None), "WhatsApp": (r"^WA_|WHATSAPP", None), "n8n": (r"^N8N", None),
    "Почта (IMAP/SMTP)": (r"IMAP|SMTP", None), "Freelancehunt": (r"FREELANCEHUNT", None),
    "Next.js": (None, r"\"next\":"), "Streamlit": (None, r"\bstreamlit\b"),
}
# A plain word to look for first: much faster than the pattern, and most files do not have it.
DEPS = {k: (max(re.findall(r"[a-z]{4,}", dep.replace(r"\b", " ")), key=len), re.compile(dep)) for k, (_, dep) in INTEGRATIONS.items() if dep}
JS = [
    (r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(\w+)\s*(\([^)]*\)?)?", "function"),
    (r"^(?:export\s+)?const\s+(\w+)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\([^)]*\)?|\w+)\s*(?::[^=]+)?=>", "function"),
    (r"^(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+(\w+)", "class"),
    (r"^export\s+(?:interface|type)\s+(\w+)", "type"),
]
SQL = re.compile(r"^\s*create\s+(?:or\s+replace\s+)?(?:materialized\s+)?(table|function|view|trigger|type)\s+(?:if\s+not\s+exists\s+)?([\w.\"]+)", re.I)
OTHER = re.compile(r"^\s*(?:local\s+|pub\s+|public\s+|static\s+)*(?:function|func|fn)\s+([\w.:-]+)", re.I)
# Names worth more than plain words: functions, classes, tables, headings
NAMES = re.compile(r"^\s*(?:export\s+|default\s+|async\s+|public\s+|static\s+|local\s+|pub\s+)*(?:def|class|function\*?|func|fn|interface|type|const)\s+([\w.]+)"
                   r"|^#{1,4}\s+(.+)|^\s*create\s+(?:or\s+replace\s+)?(?:table|function|view)\s+(?:if\s+not\s+exists\s+)?([\w.\"]+)|<h[1-3][^>]*>([^<]+)", re.M | re.I)


def outline(path: str, text: str) -> list[dict]:
    """Functions, classes and headings of one file with line numbers."""
    ext = Path(path).suffix.lower()
    out = _python(text) if ext == ".py" else _lines(text, ext)
    return [dict(s, file=path) for s in out]


def _python(text: str) -> list[dict]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return []
    out: list[dict] = []

    def walk(node, prefix=""):
        for n in getattr(node, "body", []):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                is_cls = isinstance(n, ast.ClassDef)
                doc = (ast.get_docstring(n) or "").strip().split("\n")[0]
                sig = "" if is_cls else "(" + ", ".join(a.arg for a in n.args.args if a.arg not in ("self", "cls")) + ")"
                out.append(dict(name=prefix + n.name, line=n.lineno, end=n.end_lineno, kind="class" if is_cls else "function", sig=sig, doc=doc))
                if is_cls:
                    walk(n, n.name + ".")
    walk(tree)
    return out


def _lines(text: str, ext: str) -> list[dict]:
    out, fence, lines = [], False, text.split("\n")
    for i, ln in enumerate(lines, 1):
        hit = None
        if ext == ".md":
            if ln.lstrip().startswith("```"):
                fence = not fence
            elif not fence and (m := re.match(r"#{1,4}\s+(.+)", ln)):
                hit = (m[1].strip(), "section", "")
        elif ext == ".sql":
            if m := SQL.match(ln):
                hit = (m[2].replace('"', ""), m[1].lower(), "")
        elif ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
            for pat, kind in JS:
                if m := re.match(pat, ln):
                    hit = (m[1], kind, "")
                    break
        elif ext in CODE and (m := OTHER.match(ln)):
            hit = (m[1], "function", "")
        if hit:
            out.append(dict(name=hit[0], line=i, end=len(lines), kind=hit[1], sig=hit[2], doc=""))
    for a, b in zip(out, out[1:]):
        a["end"] = max(a["line"], b["line"] - 1)
    return out


class Index:
    """posts[field][word] lists the files with the word: file number * 256 + how often."""

    def __init__(self, root: str | Path, exclude: list[str] | tuple = ()):
        self.root, self.exclude = Path(root), set(exclude)
        self.clear()
        self.refresh()

    def clear(self) -> None:
        self.files: list[dict] = []  # a removed file keeps its place with path None
        self.at: dict[str, int] = {}
        self.posts: list[dict[str, array]] = [{}, {}, {}]  # text, names, path
        self.todo: list[int] = []
        self.env: set[str] = set()
        self.found: set[str] = set()
        self.dirs: list[str] = []
        self.changed: list[str] = []  # since the last call of `news`
        self.dead = self.words = 0
        self._names: Names | None = None
        self.more = False

    @classmethod
    def closed(cls) -> "Index":
        """An index that shows nothing: the folder is not open to the app."""
        ix = cls.__new__(cls)
        ix.root, ix.exclude = Path(), set()
        ix.clear()
        return ix

    def live(self) -> list[dict]:
        return [f for f in self.files if f["path"]]

    @property
    def names(self) -> Names:
        """Words of file and folder names. Ready at once, before the files themselves are read."""
        if self._names is None:
            self._names = Names(self.files)
        self._names.sync()
        return self._names

    @property
    def integrations(self) -> list[str]:
        return sorted(self.found | {k for k, (pat, _) in INTEGRATIONS.items() if pat and any(re.search(pat, e) for e in self.env)})

    def ready(self) -> float:
        return 1.0 if not self.todo else 1 - len(self.todo) / max(1, len(self.files))

    def _walk(self):
        self.more, n, stack = False, 0, [(str(self.root), "")]
        while stack:
            base, rel = stack.pop()
            try:
                entries = sorted(os.scandir(base), key=lambda e: e.name)
            except OSError:
                continue
            down = []
            for e in entries:
                try:
                    if e.is_dir(follow_symlinks=False):
                        if e.stat(follow_symlinks=False).st_reparse_tag != JUNCTION and e.name not in SKIP_DIRS and rel + e.name not in self.exclude and (e.name[0] != "." or e.name in KEEP_HIDDEN):
                            down.append((e.path, rel + e.name + "/"))
                    elif e.is_file(follow_symlinks=False) and (e.name in ENV_SAMPLES or not (PRIVATE.search(e.name) or NOISE.search(e.name))):
                        s = e.stat(follow_symlinks=False)
                        n += 1
                        if n > MAX_FILES:
                            self.more = True
                            return
                        yield rel + e.name, s.st_size, s.st_mtime, bool(s.st_file_attributes & CLOUD)
                except OSError:
                    continue
            if not rel:
                self.dirs = [d[1][:-1] for d in down if d[1][0] != "."]
            stack += reversed(down)

    def news(self) -> list[str]:
        out, self.changed = self.changed, []
        return out

    def refresh(self) -> None:
        """Look for new, changed and removed files."""
        seen, first = set(), not self.files
        for path, size, mtime, cloud in self._walk():
            seen.add(path)
            i = self.at.get(path)
            if i is not None and self.files[i]["mtime"] == mtime and self.files[i]["size"] == size:
                continue
            if i is not None:
                self._drop(path)
            if not first:
                self.changed.append(path)
            self.at[path] = len(self.files)
            self.todo.append(len(self.files))
            self.files.append(dict(path=path, size=size, mtime=mtime, lines=0, n=0, names=0, cloud=cloud))
        for path in [p for p in self.at if p not in seen]:
            self._drop(path)
        if self.dead > 200 and self.dead > len(self.files) / 3:  # too many leftovers: start clean
            news = self.changed
            self.clear()
            self.refresh()
            self.changed = news

    def _drop(self, path: str) -> None:
        f = self.files[self.at.pop(path)]
        self.words -= f["n"]
        f["path"], self.dead = None, self.dead + 1

    def read(self, seconds: float = 1e9) -> None:
        """Read the waiting files, but no longer than `seconds`. Small files first."""
        if not self.todo:
            return
        self.todo.sort(key=lambda i: -self.files[i]["size"])
        stop = time.monotonic() + seconds
        while self.todo:
            i = self.todo.pop()
            if self.files[i]["path"]:
                self._read(i, self.files[i])
            if time.monotonic() > stop:
                return

    def text(self, path: str) -> str:
        return docs.text(self.root / path)

    def _read(self, i: int, f: dict) -> None:
        path = f["path"]
        name, ext = path.rpartition("/")[2], os.path.splitext(path)[1].lower()
        self._add(2, i, Counter(stem(w) for w in split(path)))
        sample, manifest = name in ENV_SAMPLES, name in MANIFESTS or re.match(r"requirements.*\.txt$", name)
        if name.startswith(("docker-compose", "compose.")) or name == "Dockerfile":
            self.found.add("Docker")
        if name == "vercel.json":
            self.found.add("Vercel")
        if path.startswith(".github/workflows/"):
            self.found.add("GitHub Actions")
        if f["cloud"] or not (sample or manifest or docs.readable(ext, f["size"])):
            return
        try:
            text = self.text(path)
        except Exception:  # a broken or busy document is still found by its name
            return
        if sample:
            self.env |= set(re.findall(r"^\s*(?:export\s+)?([A-Za-z_]\w*)\s*=", text, re.M))
            return
        if ext in CODE:
            self.env |= {a or b for a, b in ENV_USE.findall(text)}
        if manifest or ext in CODE:
            low = text.lower()
            self.found |= {k for k, (word, dep) in DEPS.items() if k not in self.found and word in low and dep.search(low)}
        if manifest:
            return
        body: Counter = Counter()
        for w, n in Counter(split(text)).items():
            body[stem(w)] += n
        f["lines"], f["n"] = text.count("\n") + 1, sum(body.values())
        self.words += f["n"]
        self._add(0, i, body)
        names = NAMES.findall(text)
        f["names"] = len(names)
        self._add(1, i, Counter(stem(w) for m in names for part in m for w in split(part)))

    def _add(self, field: int, i: int, words: Counter) -> None:
        posts = self.posts[field]
        for w, n in words.items():
            if w:
                (posts.get(w) or posts.setdefault(w, array("I"))).append(i << 8 | min(n, 255))


def scan(root: str | Path, exclude: list[str] | tuple = ()) -> Index:
    ix = Index(root, exclude)
    ix.read()
    return ix
