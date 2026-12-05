"""Optional local AI through Ollama. Nothing leaves this PC."""
from __future__ import annotations

import json
import socket
import urllib.request

URL = "http://127.0.0.1:11434"
MODEL = "qwen2.5:7b"  # the preferred one; any other installed model will do


def _call(path: str, body: dict | None, timeout: float) -> dict:
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(URL + path, data, {"Content-Type": "application/json"})
    # Ignore system proxies: this must stay on the local machine.
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout) as r:
        return json.load(r)


def model() -> str:
    """The installed model to use, or "" if Ollama is not running."""
    try:
        # Without Ollama, Windows would retry the connection for two seconds. A running one answers at once.
        socket.create_connection(("127.0.0.1", 11434), .15).close()
        names = [m["name"] for m in _call("/api/tags", None, 2).get("models", []) if "embed" not in m["name"]]
    except (OSError, ValueError, KeyError):
        return ""
    return MODEL if MODEL in names else names[0] if names else ""


def _generate(prompt: str, n: int, **opts) -> str:
    try:
        return _call("/api/generate", dict(model=model(), prompt=prompt, stream=False, options=dict(temperature=0, num_predict=n, **opts)), 120)["response"].strip()
    except (OSError, ValueError, KeyError) as e:
        raise RuntimeError("Локальный ИИ не ответил. Проверьте, что Ollama запущена.") from e


def keywords(task: str) -> str:
    """English words that such code would probably contain."""
    return _generate("List up to 8 English words likely to appear in file or function names for this coding task. "
                     "Only the words, separated by spaces.\nTask: " + task[:1500], 40)[:200]


def ask(context: str, question: str) -> str:
    return _generate("Ответь по-русски, коротко, только по данным ниже. Если ответа в них нет, так и скажи.\n\n"
                     f"{context[:14000]}\n\nВопрос: {question[:1500]}", 350, num_ctx=8192)
