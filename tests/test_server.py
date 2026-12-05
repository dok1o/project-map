import json, os, socket, sys, tempfile, threading, unittest, urllib.error, urllib.request
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app as A, worker

class Direct:
    """Runs the reader in this process. The real container is checked in test_sandbox.py."""
    def call(self, op, **a): return json.loads(json.dumps(worker.handle(op, a)))

class Server(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.app = A.App(Path(self.tmp.name) / "d", Direct())
        self.s = A.make_server(self.app, 0); threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.t = {"X-Token": self.app.token}
    def tearDown(self): self.s.shutdown(); self.s.server_close(); self.tmp.cleanup()
    def call(self, path, body=None, **h):
        r = urllib.request.Request(f"http://127.0.0.1:{self.s.server_port}{path}", None if body is None else json.dumps(body).encode(), h)
        try:
            with urllib.request.urlopen(r) as x: return x.status, x.read().decode("utf8", "replace")
        except urllib.error.HTTPError as e:
            with e: return e.code, e.read().decode()
    def test_other_sites_and_programs_are_blocked(self):
        self.assertEqual(self.call("/", Host="evil.example")[0], 403)
        for p in ("/", "/?k=wrong", "/alive", "/alive?k=wrong"): self.assertEqual(self.call(p)[0], 403, p)
        self.assertEqual(self.call("/api/state", {})[0], 403)
        for p in ("/app.js", "/app.css", "/galaxy.png", "/space.js", "/?k=" + self.app.token): self.assertEqual(self.call(p)[0], 200, p)
        for p in ("/../app.py", "/data/projects.json", "/session.json"): self.assertEqual(self.call(p)[0], 404, p)
        self.assertNotIn(self.app.token, self.call("/app.js")[1])
    def test_page_cannot_choose_a_folder(self):
        with mock.patch.object(A.sandbox, "grant") as g:
            self.assertEqual(self.call("/api/add", {"name": "A", "path": self.tmp.name, "folder": True}, **self.t)[0], 400)
            g.assert_not_called()
            self.app._picked = Path(self.tmp.name)  # what the Windows dialog leaves behind
            pid = json.loads(self.call("/api/add", {"name": "A", "folder": True}, **self.t)[1])["id"]
            g.assert_called_once_with(Path(self.tmp.name))
        self.assertIn("Проект: A", json.loads(self.call("/api/pack", {"id": pid, "task": ""}, **self.t)[1])["text"])
        self.assertEqual(self.call("/api/pack", {"id": "../x"}, **self.t)[0], 404)
        self.assertEqual(self.call("/api/__init__", {}, **self.t)[0], 404)
        with mock.patch.object(A.sandbox, "revoke") as r:
            self.assertEqual(self.call("/api/remove", {"id": pid}, **self.t)[0], 200); r.assert_called_once()
    def test_folder_and_name_can_be_changed(self):
        one, two = Path(self.tmp.name) / "one", Path(self.tmp.name) / "two"
        for d in (one, two): d.mkdir(); (d / "a.py").write_text(f"def {d.name}(): pass")
        pid = self.app.store.add("G", None, "x/y")["id"]; edit = lambda **b: self.call("/api/edit", {"id": pid, **b}, **self.t)[0]
        with mock.patch.object(A.sandbox, "grant") as g, mock.patch.object(A.sandbox, "revoke") as r:
            self.assertEqual(edit(folder=True, path=str(one)), 400); g.assert_not_called()  # only from the Windows dialog
            self.app._picked = one; self.assertEqual(edit(folder=True, name=" "), 400); g.assert_not_called()
            self.assertEqual(edit(folder=True), 200); g.assert_called_once_with(one); r.assert_not_called()  # the folder was not lost by the mistake
            self.app._picked = two; self.assertEqual(edit(folder=True, name="New"), 200); r.assert_called_once_with(str(one))
            p = self.app.store.get(pid); self.assertEqual((p["name"], p["path"], p["repo"]), ("New", str(two), "x/y"))
            self.assertTrue(self.app.store.card(pid).startswith("# New\n"))
            self.assertEqual([f["path"] for f in self.app.search({"task": "two"})["parts"][0]["files"]], ["a.py"])
            r.reset_mock(); self.app.store.add("Same", str(two)); self.app.remove({"id": pid}); r.assert_not_called()  # another project still uses it
    def test_one_folder_is_added_only_once(self):
        d = Path(self.tmp.name) / "Proj"; d.mkdir(); add = lambda n: self.call("/api/add", {"name": n, "folder": True}, **self.t)
        with mock.patch.object(A.sandbox, "grant"), mock.patch.object(A.sandbox, "revoke"):
            self.app._picked = d; pid = json.loads(add("A")[1])["id"]
            self.app._picked = Path(str(d).upper() + "\\"); code, body = add("B")  # the same folder written another way
            self.assertEqual(code, 400); self.assertIn("уже добавлена в проект «A»", body); self.assertEqual(len(self.app.store.list()), 1)
            self.app._picked = d; self.assertEqual(self.call("/api/edit", {"id": pid, "folder": True, "name": "A2"}, **self.t)[0], 200)  # its own folder again is fine
    def test_wide_and_private_folders_are_refused(self):
        h = Path.home()
        for p in (h, h / "Desktop", h.parent, Path(h.anchor), h / "AppData/Local", h / ".ssh", Path(os.environ["SystemRoot"]), Path(os.environ["SystemRoot"]) / "System32"):
            if p.is_dir():
                with self.assertRaises(ValueError, msg=str(p)): A.check_folder(str(p))
    def test_only_connected_repositories(self):
        pid = self.app.store.add("B", None)["id"]
        with mock.patch.object(A.github, "api") as api:
            for n in ("branch", "merge", "review"): self.assertEqual(self.call("/api/" + n, {"id": pid, "repo": "x/y", "base": "main", "name": "z", "sha": "1"}, **self.t)[0], 400)
            api.assert_not_called()
    def test_github_works_only_when_switched_on(self):
        pid = self.app.store.add("R", None, "x/y")["id"]; call = lambda n, **b: self.call("/api/" + n, b, **self.t)
        with mock.patch.object(A.github, "api", return_value=[]) as api:
            for n, b in {"repos": {}, "branch": {"id": pid, "base": "m", "name": "z"}, "merge": {"id": pid, "base": "m", "name": "z", "sha": "1"}, "connect": {"id": pid, "repo": "a/b"}, "add": {"name": "N", "repo": "a/b"}}.items():
                self.assertIn("GitHub выключен", call(n, **b)[1], n)
            self.assertEqual(call("inbox"), (200, "[]")); api.assert_not_called()
            api.side_effect = A.github.GitHubError("нет gh"); self.assertEqual(call("settings", github=True)[0], 400); self.assertNotIn("github", self.app.store.settings())
            api.side_effect = None; self.assertEqual(call("settings", github=True)[0], 200)
            self.assertEqual((call("repos")[0], call("connect", id=pid, repo="a/b")[0], self.app.store.get(pid)["repo"]), (200, 200, "a/b"))
            call("settings", github=False); self.assertEqual(self.app.store.get(pid)["repo"], "a/b")  # switched off, not forgotten
        (Path(self.tmp.name) / "d/settings.json").unlink()
        self.assertTrue(A.App(Path(self.tmp.name) / "d", Direct()).store.settings()["github"])  # an older copy with repositories stays connected
    def test_many_connections_at_once_are_not_refused(self):
        s = A.make_server(self.app, 0); self.addCleanup(s.server_close)  # nobody accepts yet, like a busy weak PC
        for _ in range(60):
            c = socket.create_connection(s.server_address, timeout=.5); self.addCleanup(c.close)
    def test_files_stay_inside_the_folder(self):
        root = Path(self.tmp.name) / "p"; root.mkdir(); (root / "a.py").write_text("def pay(): pass"); (root / ".env").write_text("K=1"); (root / "run.exe").write_text("x")
        (Path(self.tmp.name) / "out.txt").write_text("outside")
        pid = self.app.store.add("P", str(root))["id"]
        with mock.patch.object(A.os, "startfile") as start, mock.patch.object(A.subprocess, "Popen") as run:
            for path in ("../out.txt", ".env", "no.txt", str(Path(self.tmp.name) / "out.txt"), "C:/Windows/win.ini"):
                for name in ("show", "view"): self.assertEqual(self.call("/api/" + name, {"id": pid, "path": path}, **self.t)[0], 400, path)
            start.assert_not_called(); run.assert_not_called()
            self.app.show({"id": pid, "path": "a.py"}); self.assertNotIn("python", str(run.call_args).lower()); start.assert_not_called()  # an editor, not Python
            self.app.show({"id": pid, "path": "run.exe"}); self.assertIn("/select", str(run.call_args)); start.assert_not_called()
        self.assertIn("pay", self.app.view({"id": pid, "path": "a.py"})["text"])
        self.assertEqual([f["path"] for f in self.app.search({"task": "pay"})["parts"][0]["files"]], ["a.py"])
        self.assertEqual(self.app.list({"id": pid})["files"][0]["path"], "a.py")
        only_github = self.app.store.add("G", None)["id"]
        self.assertEqual(self.call("/api/show", {"id": only_github, "path": "app.py"}, **self.t)[0], 400)
    def test_settings_take_only_known_values(self):
        self.app.settings({"look": "garden", "done": True, "evil": 1, "motion": "<b>"})
        self.assertEqual(self.app.store.settings(), {"look": "garden", "done": True})
        self.assertEqual(self.app.settings({"user": " Аня \n Ли " + "x" * 99})["user"], ("Аня Ли " + "x" * 99)[:40])
        self.assertIn('data-look="garden"', self.call("/?k=" + self.app.token)[1])
        self.assertEqual(self.call("/garden.js")[0], 200)
    def test_works_without_github_and_local_ai(self):
        with mock.patch.object(A.local_ai, "URL", "http://127.0.0.1:9"), mock.patch.dict(os.environ, {"PATH": ""}):
            self.assertEqual(json.loads(self.call("/api/state", {}, **self.t)[1])["projects"], [])
            for name in ("inbox", "search", "watch", "recent"): self.assertEqual(self.call("/api/" + name, {"task": "x"}, **self.t)[0], 200, name)
    def test_dialogs_stay_in_memory_only(self):
        call = lambda b: json.loads(self.call("/api/dialogs", b, **self.t)[1])
        for i in "ab": call({"save": {"id": i, "title": "Секрет " + i, "project": "p", "items": [i]}})
        self.assertEqual([d["id"] for d in call({})], ["b", "a"])
        self.assertEqual(call({"id": "a"})["items"], ["a"])
        self.assertEqual(self.call("/api/dialogs", {"id": "x"}, **self.t)[0], 404)
        saved = [f for f in Path(self.tmp.name).rglob("*") if f.is_file() and "Секрет" in f.read_text("utf8", "replace")]
        self.assertEqual(saved, [])
        with mock.patch.object(A, "DIALOGS", 150): self.assertEqual([d["id"] for d in call({"save": {"id": "c", "title": "c", "project": "p", "items": ["x" * 200]}})], ["c"])
        self.assertEqual(A.App(Path(self.tmp.name) / "d", Direct()).dialogs({}), [])  # gone after a restart
    def test_app_exits_only_after_page_closes(self):
        page = urllib.request.urlopen(f"http://127.0.0.1:{self.s.server_port}/alive?k={self.app.token}"); page.read(1)
        t = threading.Thread(target=A.wait_closed, args=(self.app, 1, 1), daemon=True); t.start()
        t.join(3); self.assertTrue(t.is_alive())
        page.close(); t.join(12); self.assertFalse(t.is_alive())

if __name__ == "__main__": unittest.main()
