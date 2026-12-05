"""Build projmap/words.txt from tools/pairs.jsonl (English word -> Russian words, written once by a local model)."""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from projmap.words import stem

near = defaultdict(dict)
for line in (HERE / "pairs.jsonl").read_text("utf8").splitlines():
    d = json.loads(line)
    en = stem(d["w"])
    for place, ru in enumerate(dict.fromkeys(re.findall(r"[а-яё]{3,}", d["ru"].lower()))):
        if en and (r := stem(ru)):
            c = max(40, 100 - 15 * place)
            near[r][en] = max(near[r].get(en, 0), c)
            near[en][r] = max(near[en].get(r, 0), c)
rows = [" ".join([w] + [f"{x}{c}" for x, c in sorted(v.items(), key=lambda x: -x[1])[:8]]) for w, v in sorted(near.items())]
(HERE.parent / "projmap/words.txt").write_text("\n".join(rows), "utf8")
print(len(rows), "слов")
