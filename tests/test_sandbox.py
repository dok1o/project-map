"""Real AppContainer checks. Run with the installed runtime: see build.py."""
import json, os, socket, sys, tempfile, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from projmap import sandbox

PY = Path(os.environ["LOCALAPPDATA"]) / "Programs/ProjectMap/runtime/pythonw.exe"
PROBE = r'''
import json, os, socket, subprocess, sys
def attempt(f):
    try: f(); return "ALLOWED"
    except Exception as e: return type(e).__name__
a = json.loads(sys.stdin.readline())
def net(host, port):
    s = socket.create_connection((host, port), 4); s.close()
print(json.dumps({
  "granted": attempt(lambda: open(a["granted"]).read()),
  "write": attempt(lambda: open(a["granted"], "a").write("x")),
  "secret": attempt(lambda: open(a["secret"]).read()),
  "home": attempt(lambda: os.listdir(a["home"])),
  "desktop": attempt(lambda: os.listdir(a["home"] + "/Desktop")),
  "ssh": attempt(lambda: os.listdir(a["home"] + "/.ssh")),
  "internet": attempt(lambda: net("1.1.1.1", 443)),
  "localhost": attempt(lambda: net("127.0.0.1", a["port"])),
  "program": attempt(lambda: subprocess.run(["C:/Windows/System32/whoami.exe"], capture_output=True)),
  "env": sorted(os.environ)}), flush=True)
'''

@unittest.skipUnless(PY.exists(), "app is not installed")
class Sandbox(unittest.TestCase):
    def test_only_granted_folder_is_readable(self):
        with tempfile.TemporaryDirectory() as t, socket.create_server(("127.0.0.1", 0)) as srv:
            ok, no = Path(t) / "ok", Path(t) / "no"
            ok.mkdir(); no.mkdir()
            (ok / "probe.py").write_text(PROBE); (ok / "a.txt").write_text("a"); (no / "b.txt").write_text("b")
            sandbox.grant(ok)
            h, wr, rd = sandbox.launch([str(PY), str(ok / "probe.py")], ok)
            wr.write(json.dumps(dict(granted=str(ok / "a.txt"), secret=str(no / "b.txt"), home=str(Path.home()), port=srv.getsockname()[1])).encode() + b"\n")
            got = json.loads(rd.readline() or b'{"dead": 1}')
            wr.close(); rd.close(); sandbox.k32.TerminateProcess(h, 0); sandbox.k32.CloseHandle(h)
            print("\n", got)
            self.assertEqual(got.pop("granted"), "ALLOWED")
            env = got.pop("env")
            self.assertFalse([k for k in env if "TOKEN" in k or "KEY" in k])
            self.assertNotIn("ALLOWED", got.values())
            self.assertEqual(len(got), 8)
            sandbox.revoke(ok)
            h, wr, rd = sandbox.launch([str(PY), str(ok / "probe.py")], PY.parent)
            self.assertEqual(rd.readline(), b"")
            wr.close(); rd.close(); sandbox.k32.CloseHandle(h)

    @unittest.skipUnless((PY.parent.parent / "app/worker.py").exists(), "app is not installed")
    def test_installed_reader_follows_permission(self):
        reader = sandbox.Reader(PY, PY.parent.parent / "app/worker.py")
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "Проект с пробелом"; root.mkdir(); (root / "bot.py").write_text("def pay(): pass")
            see = lambda: reader.call("summary", project=dict(path=str(root)))
            try:
                got = [see()]; sandbox.grant(root); got.append(see()); sandbox.revoke(root); got.append(see())
            finally:
                reader.close()
        self.assertEqual([(g["access"], g["files"]) for g in got], [("denied", 0), ("ok", 1), ("denied", 0)])

    def test_reader_leaves_memory_when_idle(self):
        reader = sandbox.Reader(PY, PY.parent.parent / "app/worker.py", rest=1)
        try:
            for _ in range(2):  # the second call starts it again
                reader.call("summary", project=dict(path=tempfile.gettempdir()))
                self.assertTrue(reader._p)
                time.sleep(2)
                self.assertIsNone(reader._p)
        finally:
            reader.close()

if __name__ == "__main__":
    unittest.main()
