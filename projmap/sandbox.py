"""Run the file reader inside a Windows AppContainer.

Windows itself then denies it personal files, the network and starting programs.
It can read only folders that were granted to its own security id with `grant`.
"""
from __future__ import annotations

import ctypes
import json
import msvcrt
import os
import subprocess
import threading
from ctypes import byref, c_size_t, c_void_p, sizeof, wintypes as w
from pathlib import Path

NAME = "ProjectMap.Reader"
NO_WINDOW = 0x08000000
EXTENDED_STARTUPINFO, UNICODE_ENV = 0x00080000, 0x00000400
ATTR_HANDLES, ATTR_SECURITY, ATTR_CHILDREN = 0x20002, 0x20009, 0x2000E

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
userenv = ctypes.WinDLL("userenv")
advapi = ctypes.WinDLL("advapi32", use_last_error=True)


class StartupInfo(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("r1", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR)] + [
        (n, w.DWORD) for n in ("x", "y", "cx", "cy", "cc", "cr", "fill", "flags")
    ] + [("show", w.WORD), ("cb2", w.WORD), ("r2", c_void_p), ("stdin", w.HANDLE), ("stdout", w.HANDLE), ("stderr", w.HANDLE), ("attrs", c_void_p)]


class ProcessInfo(ctypes.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


class SecurityCapabilities(ctypes.Structure):
    _fields_ = [("sid", c_void_p), ("caps", c_void_p), ("count", w.DWORD), ("reserved", w.DWORD)]


k32.UpdateProcThreadAttribute.argtypes = [c_void_p, w.DWORD, c_size_t, c_void_p, c_size_t, c_void_p, c_void_p]
k32.InitializeProcThreadAttributeList.argtypes = [c_void_p, w.DWORD, w.DWORD, c_void_p]
k32.DeleteProcThreadAttributeList.argtypes = [c_void_p]
k32.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, c_void_p, c_void_p, w.BOOL, w.DWORD, c_void_p, w.LPCWSTR, c_void_p, c_void_p]
k32.CloseHandle.argtypes = [w.HANDLE]
k32.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
advapi.ConvertSidToStringSidW.argtypes = [c_void_p, c_void_p]
userenv.CreateAppContainerProfile.argtypes = [w.LPCWSTR] * 3 + [c_void_p, w.DWORD, c_void_p]
userenv.DeriveAppContainerSidFromAppContainerName.argtypes = [w.LPCWSTR, c_void_p]


def _sid() -> c_void_p:
    sid = c_void_p()
    if userenv.CreateAppContainerProfile(NAME, NAME, NAME, None, 0, byref(sid)) and userenv.DeriveAppContainerSidFromAppContainerName(NAME, byref(sid)):
        raise OSError("Windows не создала защищённую среду")
    return sid


def sid_text() -> str:
    out = w.LPWSTR()
    if not advapi.ConvertSidToStringSidW(_sid(), byref(out)):
        raise ctypes.WinError(ctypes.get_last_error())
    return out.value


def _icacls(*args: str) -> None:
    exe = Path(os.environ["SystemRoot"]) / "System32/icacls.exe"
    r = subprocess.run([str(exe), *args], capture_output=True, creationflags=NO_WINDOW)
    if r.returncode:
        raise OSError("Windows не изменила доступ к папке")


def grant(folder: str | Path) -> None:
    """Let the reader read this folder, and nothing else."""
    _icacls(str(folder), "/grant", f"*{sid_text()}:(OI)(CI)(RX)", "/Q")


def revoke(folder: str | Path) -> None:
    _icacls(str(folder), "/remove", f"*{sid_text()}", "/Q")


def forget() -> None:
    userenv.DeleteAppContainerProfile(NAME)


def launch(args: list[str], cwd: str | Path):
    """Start a program in the container. Returns (process handle, writer, reader)."""
    in_r, in_w = os.pipe()
    out_r, out_w = os.pipe()
    nul = os.open("NUL", os.O_RDWR)
    theirs = [in_r, out_w, nul]
    handles = (w.HANDLE * 3)(*[msvcrt.get_osfhandle(fd) for fd in theirs])
    for h in handles:
        os.set_handle_inheritable(h, True)
    size = c_size_t()
    k32.InitializeProcThreadAttributeList(None, 3, 0, byref(size))
    attrs = ctypes.create_string_buffer(size.value)
    caps, no_children = SecurityCapabilities(_sid(), None, 0, 0), w.DWORD(1)
    info, si = ProcessInfo(), StartupInfo()
    try:
        ok = k32.InitializeProcThreadAttributeList(attrs, 3, 0, byref(size))
        for key, val in ((ATTR_SECURITY, caps), (ATTR_HANDLES, handles), (ATTR_CHILDREN, no_children)):
            ok = ok and k32.UpdateProcThreadAttribute(attrs, 0, key, byref(val), sizeof(val), None, None)
        si.cb, si.flags, si.attrs = sizeof(si), 0x100, ctypes.addressof(attrs)
        si.stdin, si.stdout, si.stderr = handles
        # A minimal environment: no keys or tokens from the user's session.
        root = os.environ["SystemRoot"]
        env = ctypes.create_unicode_buffer("\0".join([f"LOCALAPPDATA={os.environ['LOCALAPPDATA']}", f"PATH={root}\\System32", f"SystemRoot={root}"]) + "\0\0")
        ok = ok and k32.CreateProcessW(args[0], ctypes.create_unicode_buffer(subprocess.list2cmdline(args)), None, None, True,
                                       EXTENDED_STARTUPINFO | UNICODE_ENV | NO_WINDOW, env, str(cwd), byref(si), byref(info))
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())
    except OSError:
        os.close(in_w)
        os.close(out_r)
        raise
    finally:
        k32.DeleteProcThreadAttributeList(attrs)
        for fd in theirs:
            os.close(fd)
    k32.CloseHandle(info.thread)
    return info.process, os.fdopen(in_w, "wb", buffering=0), os.fdopen(out_r, "rb")


class Reader:
    """Talks to worker.py in the container: one JSON line in, one JSON line out."""

    def __init__(self, python: Path, script: Path, timeout: float = 60, rest: float = 300):
        self.python, self.script, self.timeout, self.rest = python, script, timeout, rest
        self._lock, self._p, self._idle = threading.Lock(), None, None

    def _stop(self) -> None:
        if self._p:
            k32.TerminateProcess(self._p[0], 1)
            k32.CloseHandle(self._p[0])
            for f in self._p[1:]:
                f.close()
            self._p = None

    def call(self, op: str, **args):
        with self._lock:
            if self._idle:
                self._idle.cancel()
            if not self._p:
                self._p = launch([str(self.python), str(self.script)], self.script.parent)
            handle = self._p[0]
            timer = threading.Timer(self.timeout, k32.TerminateProcess, (handle, 1))
            timer.start()
            try:
                self._p[1].write(json.dumps(dict(args, op=op)).encode() + b"\n")
                line = self._p[2].readline()
            except OSError:
                line = b""
            finally:
                timer.cancel()
            if not line:
                self._stop()
                raise RuntimeError("Чтение проекта прервалось. Попробуйте ещё раз.")
            # Free the memory after a quiet while. The next call starts it again.
            self._idle = threading.Timer(self.rest, self.close)
            self._idle.daemon = True
            self._idle.start()
        out = json.loads(line)
        if "error" in out:
            raise ValueError(out["error"])
        return out["ok"]

    def close(self) -> None:
        with self._lock:
            self._stop()
