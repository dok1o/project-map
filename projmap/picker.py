"""The Windows folder window, attached to the app window.

Windows hides windows opened by a background program behind the active one.
A window that belongs to the app window always stays above it.
"""
from __future__ import annotations

import ctypes
import uuid
from ctypes import byref, c_void_p, wintypes as w

ole32, user32 = ctypes.OleDLL("ole32"), ctypes.WinDLL("user32")
user32.GetForegroundWindow.restype = w.HWND
user32.SetThreadDpiAwarenessContext.argtypes = [c_void_p]
CLASS, DIALOG = "DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7", "D57C7288-D4AD-4768-BE02-9D969532D960"
PICK_FOLDERS, CANCELLED = 0x02000000 | 0x40 | 0x20 | 0x8, 0x800704C7


def _guid(text: str):
    return ctypes.create_string_buffer(uuid.UUID(text).bytes_le, 16)


def _call(obj: c_void_p, index: int, *args) -> int:
    """Call a COM method by its place in the interface."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(c_void_p))).contents
    kinds = [type(a) if isinstance(a, (ctypes._SimpleCData, ctypes.Array)) else c_void_p for a in args]
    return ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p, *kinds)(table[index])(obj, *args) & 0xFFFFFFFF


def app_window(title: str) -> int | None:
    """The app window: the active one if it is ours, else the topmost with this title."""
    def named(h) -> bool:
        text = ctypes.create_unicode_buffer(200)
        user32.GetWindowTextW(w.HWND(h), text, 200)
        return bool(user32.IsWindowVisible(w.HWND(h))) and text.value.startswith(title)

    front, found = user32.GetForegroundWindow(), []
    if front and named(front):
        return front

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(h, _):
        if named(h):
            found.append(h)
        return not found

    user32.EnumWindows(each, 0)
    return found[0] if found else None


def choose_folder(title: str, owner: int | None) -> str:
    """Returns the chosen path, or an empty string if the user cancelled."""
    user32.SetThreadDpiAwarenessContext(c_void_p(-4))  # sharp text on scaled screens
    ole32.CoInitializeEx(None, 2)
    dialog, item, path = c_void_p(), c_void_p(), c_void_p()
    try:
        ole32.CoCreateInstance(_guid(CLASS), None, 1, _guid(DIALOG), byref(dialog))
        _call(dialog, 9, w.DWORD(PICK_FOLDERS))  # SetOptions
        _call(dialog, 17, w.LPCWSTR(title))  # SetTitle
        code = _call(dialog, 3, w.HWND(owner))  # Show
        if code == CANCELLED:
            return ""
        if code or _call(dialog, 20, byref(item)) or _call(item, 5, w.DWORD(0x80058000), byref(path)):  # GetResult, GetDisplayName
            raise OSError("Windows не открыла окно выбора папки")
        return ctypes.wstring_at(path)
    finally:
        if path:
            ole32.CoTaskMemFree(path)
        for obj in (item, dialog):
            if obj:
                _call(obj, 2)  # Release
        ole32.CoUninitialize()
