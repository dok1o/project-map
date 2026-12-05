"""Project map: the window and the gatekeeper.

Project files are read only by worker.py inside a Windows container. This process never opens them.
It keeps the list of allowed folders and repositories, talks to GitHub, and shows the window.
"""
from __future__ import annotations

import ctypes
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from projmap import PRIVATE, github, local_ai, picker, sandbox
from projmap.store import Store

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if HERE.name == "app" else HERE
PORT = 8765
DIALOGS = 8_000_000  # characters of dialogs kept in memory, oldest go first
LOOKS = ("space", "lines", "garden")
STATIC = {"/galaxy.png": "image/png", "/app.css": "text/css"} | {f"/{n}.js": "text/javascript" for n in ("app", "files", "paper", "setup", "stage", *LOOKS)}
# What a click on a file may do. Documents open in their own program. Code opens in an editor and is never run.
OPEN = set(".pdf .docx .doc .xlsx .xls .pptx .ppt .odt .ods .odp .rtf .txt .md .csv .png .jpg .jpeg .gif .webp .bmp .svg .mp3 .wav .mp4 .mkv .avi .mov .html .htm".split())
NEVER = set(".exe .com .scr .msi .msix .appx .lnk .url .dll .cpl .hta .reg .jar .iso .zip .rar .7z .docm .xlsm .pptm .chm".split())
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-src blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
TITLE = "Карта проектов"


def check_folder(path: str) -> Path:
    """Refuse folders that hold far more than one project."""
    p = Path(os.path.realpath(path))
    home = Path.home()
    if not p.is_dir():
        raise ValueError("Такой папки нет")
    whole = {home / n for n in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music", "OneDrive")} | {home, Path(p.anchor)}
    system = [Path(os.environ[k]) for k in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData") if k in os.environ] + [home / "AppData"]
    if p in whole or p in home.parents or any(p == s or s in p.parents for s in system):
        raise ValueError("Эту папку нельзя открыть целиком: в ней личные или системные файлы. Выберите папку одного проекта.")
    if home in p.parents and any(part.startswith(".") for part in p.relative_to(home).parts):
        raise ValueError("В этой папке могут лежать ключи и пароли. Её открыть нельзя.")
    return p


def editor(path: Path, line: int) -> list[str]:
    for base, part in (("LOCALAPPDATA", "Programs/Microsoft VS Code/Code.exe"), ("ProgramFiles", "Microsoft VS Code/Code.exe")):
        exe = Path(os.environ.get(base, "")) / part
        if exe.is_file():
            return [str(exe), "-g", f"{path}:{line}"]
    return ["notepad.exe", str(path)]


class App:
    def __init__(self, data: Path, reader):
        self.store, self.reader, self.token = Store(data), reader, secrets.token_urlsafe(24)
        self._lock, self._picked = threading.Lock(), None
        self.pages, self.seen = 0, False
        self._dialogs: dict[str, dict] = {}
        if "github" not in self.store.settings() and any(p.get("repo") for p in self.store.list()):
            self.store.settings(github=True)  # repositories were connected before there was a switch

    def page(self, delta: int) -> None:
        with self._lock:
            self.pages += delta
            self.seen = True

    # Projects
    def state(self, _b: dict) -> dict:
        out = []
        for p in self.store.list():
            s, card = self.reader.call("summary", project=p), self.store.card(p["id"])
            named = card.partition("## Коннекторы")[2].partition("## ")[0]
            s["integrations"] = sorted(set(s["integrations"]) | {n for n in SERVICES if n in named})
            out.append(dict(p, card=card, **s))
        return dict(projects=out, links=self.store.links(), ai=bool(local_ai.model()), settings=self.store.settings())

    def settings(self, b: dict) -> dict:
        allowed = dict(look=LOOKS, motion=("full", "calm"), target=("claude", "gpt", "local", "find"), done=(True, False), github=(True, False))
        new = {k: v for k, v in b.items() if k in allowed and v in allowed[k]}
        if isinstance(b.get("user"), str):
            new["user"] = " ".join(b["user"].split())[:40]
        if new.get("github"):
            github.repos()  # says what is missing: the program, the sign-in or the internet
        with self._lock:
            return self.store.settings(**new)

    # Files
    def _some(self, b: dict) -> list[dict]:
        return [self.store.get(b["id"])] if b.get("id") else self.store.list()

    def search(self, b: dict) -> dict:
        return self.reader.call("search", projects=self._some(b), task=str(b.get("task", ""))[:2000], typing=bool(b.get("typing")),
                                here=self.store.get(b["here"])["id"] if b.get("here") else None)

    def watch(self, _b: dict) -> dict:
        return self.reader.call("watch", projects=self.store.list())

    def recent(self, b: dict) -> list:
        return self.reader.call("recent", projects=self._some(b))

    def list(self, b: dict) -> dict:
        return self.reader.call("list", project=self.store.get(b["id"]), folder=str(b.get("folder", "")))

    def view(self, b: dict) -> dict:
        return self.reader.call("view", project=self.store.get(b["id"]), path=str(b["path"]))

    def bytes(self, b: dict) -> dict:
        return self.reader.call("bytes", project=self.store.get(b["id"]), path=str(b["path"]), part=str(b.get("part", "")))

    def show(self, b: dict) -> dict:
        """Open a file of an allowed project, or show it in its folder."""
        p = self.store.get(b["id"])
        self.reader.call("known", project=p, path=str(b["path"]))  # fails if the folder is closed or the file is private
        root = Path(os.path.realpath(p["path"]))
        path = Path(os.path.realpath(root / str(b["path"])))
        if path == root or root in path.parents and path.is_dir() and not PRIVATE.search(path.name):
            os.startfile(path)
            return {}
        if root not in path.parents or not path.is_file() or PRIVATE.search(path.name):
            raise ValueError("Файл не найден")
        ext = path.suffix.lower()
        if b.get("folder") or ext in NEVER:
            subprocess.Popen(f'explorer /select,"{path}"')
        elif ext in OPEN:
            os.startfile(path)
        else:
            subprocess.Popen(editor(path, int(b.get("line") or 1)))
        return {}

    def about(self, b: dict) -> dict:
        return dict(text=self.reader.call("about", project=self.store.get(b["id"])))

    def pack(self, b: dict) -> dict:
        p, task, extra, note = self.store.get(b["id"]), str(b.get("task", ""))[:20000], "", ""
        if b.get("smart") and task.strip():
            try:
                extra = local_ai.keywords(task)
            except RuntimeError as e:
                note = str(e) + " Собрано обычным поиском."
        target = "gpt" if b.get("target") == "gpt" else "claude"
        return dict(self.reader.call("pack", project=p, card=self.store.card(p["id"]), task=task, target=target, extra=extra), note=note)

    def ask(self, b: dict) -> dict:
        q = str(b.get("task", ""))
        if not q.strip():
            raise ValueError("Напишите вопрос")
        return dict(answer=local_ai.ask(self.pack(dict(id=b["id"], task=q, target="gpt"))["text"], q))

    def dialogs(self, b: dict) -> dict | list:
        """Dialogs are kept in memory only, never on disk: closing the app erases them."""
        with self._lock:
            if "id" in b:
                return json.loads(self._dialogs[b["id"]]["text"])
            if d := b.get("save"):
                self._dialogs.pop(str(d["id"]), None)
                self._dialogs[str(d["id"])] = dict(title=str(d["title"])[:120], project=d["project"], text=json.dumps(d))
                while len(self._dialogs) > 1 and sum(len(x["text"]) for x in self._dialogs.values()) > DIALOGS:
                    del self._dialogs[next(iter(self._dialogs))]
            return [dict(id=k, title=x["title"], project=x["project"]) for k, x in reversed(self._dialogs.items())]

    def card(self, b: dict) -> dict:
        self.store.save_card(b["id"], str(b["text"]))
        return {}

    def open(self, b: dict) -> dict:
        folder = Path(self.store.get(b["id"])["path"] or "")
        if not folder.is_absolute() or not folder.is_dir():
            raise ValueError("Папка не найдена")
        os.startfile(folder)
        return {}

    # Access: a folder can only come from the Windows dialog, never from the page.
    def pick(self, _b: dict) -> dict:
        path = picker.choose_folder("Выберите папку проекта", picker.app_window(TITLE))
        self._picked = check_folder(path) if path else None
        return dict(path=str(self._picked or ""), name=self._picked.name if self._picked else "")

    def _form(self, b: dict, name: str = "", pid: str | None = None) -> tuple[str, Path | None]:
        """The name and the picked folder. Nothing is changed or forgotten until both are right."""
        name = " ".join(str(b.get("name", name)).split())[:80]
        if not name:
            raise ValueError("Укажите название проекта")
        if b.get("folder") and not self._picked:
            raise ValueError("Сначала выберите папку")
        path = self._picked if b.get("folder") else None
        same = lambda x: os.path.normcase(os.path.realpath(x))
        for p in self.store.list():  # one folder belongs to one project
            if path and p["path"] and p["id"] != pid and same(p["path"]) == same(path):
                raise ValueError(f"Эта папка уже добавлена в проект «{p['name']}»")
        return name, path

    def _describe(self, p: dict) -> None:
        """Fill the card from the folder, unless something is written there already."""
        if any(x.strip() and not x.startswith("#") for x in self.store.card(p["id"]).split("\n")):
            return
        try:
            text = self.reader.call("about", project=p)
        except RuntimeError:
            return
        if text:
            self.store.save_card(p["id"], f"# {p['name']}\n\n{text}\n")

    def add(self, b: dict) -> dict:
        name, path = self._form(b)
        repo = self._check(b.get("repo"))
        if not path and not repo:
            raise ValueError("Выберите папку или репозиторий" if self.store.settings().get("github") else "Выберите папку")
        if path:
            sandbox.grant(path)  # picking the folder in the Windows dialog is the permission
        p = self.store.add(name, str(path) if path else None, repo)
        if path:
            self._picked = None
            self._describe(p)
        return p

    def edit(self, b: dict) -> dict:
        """A new name, a new folder, or both."""
        old = self.store.get(b["id"])
        name, path = self._form(b, old["name"], old["id"])
        if path:
            sandbox.grant(path)
            self._leave(old, path)
        self.store.update(old["id"], name=name, path=str(path) if path else old["path"])
        if (card := self.store.card(old["id"])).startswith(f"# {old['name']}\n"):
            self.store.save_card(old["id"], f"# {name}" + card[len(old["name"]) + 2 :])
        if path:
            self._picked = None
            self._describe(self.store.get(old["id"]))
        return {}

    def _leave(self, p: dict, new: Path | None = None) -> None:
        """Close a folder the project no longer needs, unless another project uses it."""
        used = {Path(x["path"]) for x in self.store.list() if x["path"] and x["id"] != p["id"]} | {new}
        if p["path"] and Path(p["path"]) not in used and Path(p["path"]).is_dir():
            sandbox.revoke(p["path"])

    def allow(self, b: dict) -> dict:
        sandbox.grant(check_folder(self.store.get(b["id"])["path"]))
        return {}

    def deny(self, b: dict) -> dict:
        path = self.store.get(b["id"])["path"]
        if path and Path(path).is_dir():
            sandbox.revoke(path)
        return {}

    def remove(self, b: dict) -> dict:
        self._leave(self.store.get(b["id"]))
        self.store.remove(b["id"])
        return {}

    def connect(self, b: dict) -> dict:
        self.store.update(b["id"], repo=self._check(b.get("repo")), base=None)
        return {}

    # GitHub: only when it is switched on, and only repositories the user connected.
    def _need(self) -> None:
        if not self.store.settings().get("github"):
            raise ValueError("GitHub выключен. Включите его в «Настройках».")

    def _check(self, repo: str | None) -> str | None:
        if not repo:
            return None
        self._need()
        return github.check(repo)

    def _repo(self, pid: str) -> dict:
        self._need()
        p = self.store.get(pid)
        if not p.get("repo"):
            raise ValueError("К проекту не подключён репозиторий")
        return p

    def inbox(self, _b: dict) -> list:
        if not self.store.settings().get("github"):
            return []

        def one(p):
            try:
                return dict(github.inbox(p["repo"], p.get("base")), id=p["id"])
            except github.GitHubError as e:
                return dict(id=p["id"], repo=p["repo"], error=str(e), pending=[], merged=0, branches=[], base="")
        with ThreadPoolExecutor(6) as ex:
            return list(ex.map(one, [p for p in self.store.list() if p.get("repo")]))

    def branch(self, b: dict) -> dict:
        return github.branch(self._repo(b["id"])["repo"], str(b["base"]), str(b["name"]))

    def review(self, b: dict) -> dict:
        p = self._repo(b["id"])
        return self.reader.call("review", project=p, card=self.store.card(p["id"]), branch=self.branch(b))

    def merge(self, b: dict) -> dict:
        return dict(sha=github.merge(self._repo(b["id"])["repo"], str(b["base"]), str(b["name"]), str(b["sha"])))

    def base(self, b: dict) -> dict:
        self.store.update(b["id"], base=str(b["base"]))
        return {}

    def repos(self, _b: dict) -> list:
        self._need()
        mine = {p.get("repo") for p in self.store.list()}
        return [r for r in github.repos() if r["repo"] not in mine]


SERVICES = ("Telegram", "Gemini", "Groq", "Ollama", "Supabase", "Vercel", "OpenAI", "PostgreSQL", "WhatsApp", "n8n", "Docker")
ACTIONS = ("state", "dialogs", "settings", "search", "watch", "recent", "list", "view", "bytes", "show", "about", "pack", "ask", "card", "open", "pick", "add", "edit", "allow", "deny", "remove", "connect", "inbox", "branch", "review", "merge", "base", "repos")


def make_server(app: App, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def reply(self, code: int, body: bytes, kind: str = "application/json"):
            self.send_response(code)
            for k, v in {"Content-Type": kind + ("" if "image" in kind else "; charset=utf-8"), "Content-Length": str(len(body)), "Cache-Control": "no-store",
                         "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def local(self) -> bool:
            # Blocks other sites that point their own domain at 127.0.0.1.
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def key(self, given: str) -> bool:
            return secrets.compare_digest(given.encode(), app.token.encode())

        def do_GET(self):
            url = urlsplit(self.path)
            if not self.local():
                return self.reply(403, b"{}")
            if url.path == "/ping":
                return self.reply(200, b"project-map", "text/plain")
            if url.path in STATIC:
                return self.reply(200, (HERE / "web" / url.path[1:]).read_bytes(), STATIC[url.path])
            if url.path not in ("/", "/alive"):
                return self.reply(404, b"{}")
            if not self.key(parse_qs(url.query).get("k", [""])[0]):
                return self.reply(403, "Откройте приложение ярлыком на рабочем столе.".encode(), "text/plain")
            if url.path == "/":
                s = app.store.settings()
                page = (HERE / "web/index.html").read_text("utf8")
                for k, v in dict(look="space", motion="full").items():
                    page = page.replace(f"{{{k}}}", s.get(k, v))
                return self.reply(200, page.encode(), "text/html")
            self.alive()

        def alive(self):
            """Stays open while the page is open, so the app knows when to exit."""
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            app.page(1)
            try:
                while True:
                    self.wfile.write(b":\n\n")
                    time.sleep(2)
            except OSError:
                pass
            finally:
                app.page(-1)

        def do_POST(self):
            name = self.path.removeprefix("/api/")
            if not self.local() or not self.key(self.headers.get("X-Token", "")) or name not in ACTIONS:
                self.connection.settimeout(1)
                try:  # an answer before the request is read would break the connection
                    self.rfile.read(min(65536, int(self.headers.get("Content-Length") or 0)))
                except (OSError, ValueError):
                    pass
                return self.reply(404 if self.local() and self.key(self.headers.get("X-Token", "")) else 403, b"{}")
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 <= size <= 1_000_000:
                    raise ValueError("Слишком большой текст")
                body = json.loads(self.rfile.read(size) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("Неверный запрос")
                code, out = 200, getattr(app, name)(body)
            except KeyError:
                code, out = 404, dict(error="Проект не найден")
            except (ValueError, RuntimeError, OSError) as e:
                code, out = 400, dict(error=str(e))
            self.reply(code, json.dumps(out, ensure_ascii=False).encode())

        def log_message(self, *_):
            pass

    class Server(ThreadingHTTPServer):
        allow_reuse_address = False  # on Windows reuse would let two copies share the port
        daemon_threads = True
        request_queue_size = 128  # the page opens many connections at once; with the usual 5 Windows refuses some and the window stays empty

    return Server(("127.0.0.1", port), Handler)


def window(url: str) -> None:
    """Open an app window in Edge, or a normal tab if Edge is missing."""
    for base in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", "")):
        exe = Path(base) / "Microsoft/Edge/Application/msedge.exe"
        if base and exe.exists():
            subprocess.Popen([str(exe), f"--app={url}", "--window-size=1320,880"])
            return
    webbrowser.open(url)


def wait_closed(app: App, first: float = 120, grace: float = 10) -> None:
    """Return once no page has been open for `grace` seconds (or none ever opened)."""
    idle = time.monotonic()
    while time.monotonic() - idle < (grace if app.seen else first):
        time.sleep(1)
        if app.pages:
            idle = time.monotonic()


def running(session: Path) -> str | None:
    """Address of the copy that is already open, if there is one."""
    try:
        s = json.loads(session.read_text())
        ping = urllib.request.urlopen(f"http://127.0.0.1:{s['port']}/ping", timeout=1).read()
        return f"http://127.0.0.1:{s['port']}/?k={s['key']}" if ping == b"project-map" else None
    except (OSError, ValueError, KeyError):
        return None


def main() -> None:
    session = ROOT / "session.json"
    if url := running(session):
        return window(url)
    reader = sandbox.Reader(ROOT / "runtime/pythonw.exe", HERE / "worker.py")
    app = App(ROOT / "data", reader)
    try:
        server = make_server(app, PORT)
    except OSError:
        server = make_server(app, 0)
    session.write_text(json.dumps(dict(port=server.server_port, key=app.token)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        if "--no-window" not in sys.argv:
            window(f"http://127.0.0.1:{server.server_port}/?k={app.token}")
        wait_closed(app, 3600 if "--no-window" in sys.argv else 120)
    finally:
        server.shutdown()
        reader.close()
        session.unlink(missing_ok=True)


def protect() -> None:
    """Run by the installer: let the reader see the program itself."""
    for d in (ROOT / "runtime", HERE):
        sandbox.grant(d)


def forget() -> None:
    """Run by the uninstaller: take back every permission the app was given."""
    for p in Store(ROOT / "data").list():
        if p.get("path") and Path(p["path"]).is_dir():
            sandbox.revoke(p["path"])
    sandbox.forget()


if __name__ == "__main__":
    try:
        {"--protect": protect, "--forget": forget}.get(sys.argv[-1], main)()
    except Exception as e:
        # Started from a shortcut there is no console, so say what went wrong.
        ctypes.windll.user32.MessageBoxW(None, f"Приложение не запустилось: {e}", TITLE, 0x10)
        raise
