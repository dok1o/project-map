"""Project list and Markdown cards. [[id]] inside a card is a link to another project."""
from __future__ import annotations

import json
import re
from pathlib import Path

TEMPLATE = """# {name}

## Суть


## Запуск


## Правила


## Связи


## Коннекторы


## Цвета

"""


class Store:
    def __init__(self, data: Path):
        self.data = Path(data)
        self.cards = self.data / "cards"
        self.cards.mkdir(parents=True, exist_ok=True)
        self.file, self.looks = self.data / "projects.json", self.data / "settings.json"

    def settings(self, **new) -> dict:
        now = json.loads(self.looks.read_text(encoding="utf8")) if self.looks.exists() else {}
        if new:
            now.update(new)
            self._write(self.looks, json.dumps(now, ensure_ascii=False))
        return now

    def list(self) -> list[dict]:
        return json.loads(self.file.read_text(encoding="utf8")) if self.file.exists() else []

    def get(self, pid: str) -> dict:
        for p in self.list():
            if p["id"] == pid:
                return p
        raise KeyError(pid)

    def add(self, name: str, path: str | None, repo: str | None = None) -> dict:
        name = name.strip()
        if not name:
            raise ValueError("Укажите название проекта")
        items = self.list()
        base = re.sub(r"[^\w]+", "-", name.lower()).strip("-_") or "project"
        pid, n = base, 2
        while any(p["id"] == pid for p in items):
            pid, n = f"{base}-{n}", n + 1
        item = dict(id=pid, name=name, path=path, exclude=[], repo=repo, base=None)
        self._write(self.file, json.dumps(items + [item], ensure_ascii=False, indent=2))
        if not (self.cards / f"{pid}.md").exists():
            self.save_card(pid, TEMPLATE.format(name=name))
        return item

    def update(self, pid: str, **fields) -> None:
        self.get(pid)
        self._write(self.file, json.dumps([dict(p, **fields) if p["id"] == pid else p for p in self.list()], ensure_ascii=False, indent=2))

    def remove(self, pid: str) -> None:
        """Forget the project. Its card stays on disk."""
        self.get(pid)
        self._write(self.file, json.dumps([p for p in self.list() if p["id"] != pid], ensure_ascii=False, indent=2))

    def card(self, pid: str) -> str:
        f = self.cards / (self.get(pid)["id"] + ".md")
        return f.read_text(encoding="utf8") if f.exists() else ""

    def save_card(self, pid: str, text: str) -> None:
        self._write(self.cards / (self.get(pid)["id"] + ".md"), text)

    def links(self) -> list[dict]:
        ids, out = {p["id"] for p in self.list()}, []
        for pid in sorted(ids):
            for line in self.card(pid).split("\n"):
                for to in re.findall(r"\[\[([^\]|]+)", line):
                    if to in ids and to != pid:
                        why = re.sub(r"^[\s*-]*", "", re.sub(r"\[\[[^\]]+\]\]\s*:?\s*", "", line)).strip()
                        out.append({"from": pid, "to": to, "why": why})
        return out

    @staticmethod
    def _write(path: Path, text: str) -> None:
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf8")
        tmp.replace(path)
