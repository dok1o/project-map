"""Learn the numbers in projmap/search.py RANK.

python tools/train.py questions.jsonl
Each line: {"part": "train" | "test", "root": folder, "file": the right file, "q": request}.
It learns only on "train" (public packages) and reports "test" (folders it has never seen).
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from projmap import scanner, search

rows = [json.loads(x) for x in Path(sys.argv[1]).read_text("utf8").splitlines()]
index = {r: scanner.scan(r) for r in {x["root"] for x in rows}}


def places(part: str, rank: dict, final: bool = False) -> list[int]:
    out = []
    for x in rows:
        if x["part"] == part:
            ix = [index[x["root"]]]
            q = search.slots(ix, x["q"], rank=rank)
            order = search.best(ix, q) if final else search.rank_files(ix, q, rank)
            found = [ix[0].files[o[2]]["path"] for o in order[:10]]
            out.append(found.index(x["file"]) + 1 if x["file"] in found else 0)
    return out


def mrr(p: list[int]) -> float:
    return sum(1 / x for x in p if x) / len(p)


def report(name: str, rank: dict) -> None:
    for part in ("train", "test"):
        p = places(part, rank, final=True)
        print(f"{name} {part}: {len(p)} запросов, первый {sum(x == 1 for x in p) / len(p):.2f}, в пятёрке {sum(0 < x < 6 for x in p) / len(p):.2f}, MRR {mrr(p):.3f}", flush=True)


random.seed(3)
best = dict(search.RANK)
report("сейчас", best)
if "--check" in sys.argv:
    sys.exit()
score = mrr(places("train", best))
for step in (1.6, 1.3, 1.15):
    for _ in range(2):
        for k in ("names", "path", "far", "cover", "k", "b", "test", "notes"):
            for factor in (step, 1 / step):
                new = dict(best, **{k: min(best[k] * factor, 1.0 if k in ("b", "far") else 9)})
                s = mrr(places("train", new))
                if s > score + 1e-4:
                    best, score = new, s
print({k: round(v, 2) for k, v in best.items()})
search.RANK.update(best)
report("после", best)
