"""Build dist/ProjectMapSetup.exe: one file that installs the app on any Windows 10 or 11. Add --install to run it here.

Nothing of yours goes in: no data folder, no cards, no settings.
"""
from __future__ import annotations

import compileall
import importlib.util
import marshal
import modulefinder
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "dist/ProjectMapSetup.exe"
CSC = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
# Parts of Python that are imported "just in case". The app talks to the internet only through gh.
UNUSED = ["ssl", "_ssl", "_hashlib", "lzma", "bz2", "unittest", "test", "tkinter", "asyncio", "multiprocessing", "pydoc", "doctest", "pdb", "sqlite3", "distutils", "setuptools"]


def runtime(to: Path) -> None:
    """A small private Python: only the modules this app uses, packed into one file."""
    base, lib = Path(sys.base_prefix), Path(sys.base_prefix) / "Lib"
    to.mkdir()
    tag = f"python{sys.version_info.major}{sys.version_info.minor}"
    for name in ("pythonw.exe", f"{tag}.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        shutil.copy2(base / name, to)
    files = {f for f in (lib / "encodings").glob("*.py")} | {lib / "stringprep.py"}
    for script in ("app.py", "worker.py"):
        finder = modulefinder.ModuleFinder([str(HERE), str(lib), str(base / "DLLs")], excludes=UNUSED)
        finder.run_script(str(HERE / script))
        files |= {Path(m.__file__) for m in finder.modules.values() if m.__file__}
    with zipfile.ZipFile(to / f"{tag}.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(files):
            if f.suffix == ".pyd":
                shutil.copy2(f, to)
            elif lib in f.parents:
                code = compile(f.read_bytes(), f.name, "exec", dont_inherit=True, optimize=2)
                z.writestr(f.relative_to(lib).with_suffix(".pyc").as_posix(), importlib.util.MAGIC_NUMBER + bytes(12) + marshal.dumps(code))
    for dll in (base / "DLLs").glob("libffi*.dll"):
        shutil.copy2(dll, to)
    (to / f"{tag}._pth").write_text("\n".join([f"{tag}.zip", ".", "..\\app", ""]), encoding="utf8")


def program(to: Path) -> None:
    for d in ("projmap", "web"):
        shutil.copytree(HERE / d, to / d, ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("app.py", "worker.py"):
        shutil.copy2(HERE / f, to)
    # The reader may not save compiled files itself. "Unchecked": the dates change when the files are unpacked.
    compileall.compile_dir(to, quiet=1, stripdir=str(to), invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)


def csharp(to: Path, *more: str) -> None:
    refs = [f"/r:{x}.dll" for x in ("System", "System.Core", "System.Drawing", "System.Windows.Forms", "System.IO.Compression")]
    subprocess.run([str(CSC), "/nologo", "/target:winexe", "/platform:x64", "/optimize", "/codepage:65001", f"/win32icon:{HERE / 'web/galaxy.ico'}",
                    f"/win32manifest:{HERE / 'installer/setup.manifest'}", f"/out:{to}", *refs, *more, str(HERE / "installer/setup.cs")], check=True)


def main() -> None:
    OUT.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        stage, payload = Path(t) / "stage", Path(t) / "app.zip"
        stage.mkdir()
        runtime(stage / "runtime")
        program(stage / "app")
        csharp(stage / "uninstall.exe")
        with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for f in sorted(stage.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(stage).as_posix())
        size = sum(f.stat().st_size for f in stage.rglob("*") if f.is_file())
        csharp(OUT, f"/resource:{payload},app.zip")
    print(f"{OUT.relative_to(HERE)}: {OUT.stat().st_size / 1e6:.1f} МБ, на диске займёт {size / 1e6:.1f} МБ")
    if "--install" in sys.argv:
        subprocess.run([str(OUT), "/quiet"], check=True)
        print("Установлено")


if __name__ == "__main__":
    main()
