"""GitHub through the signed-in `gh` tool. No keys are stored here.

Every call goes through `api`, so this file is the full list of what the app can do on GitHub.
The only call that changes anything is `merge`.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

AGENTS = {"arena": "Arena", "codex": "Codex", "claude": "Claude", "copilot": "Copilot", "cursor": "Cursor", "jules": "Jules", "devin": "Devin"}
REPO = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+")

REFS = """query($o:String!,$n:String!){repository(owner:$o,name:$n){defaultBranchRef{name}
 refs(refPrefix:"refs/heads/",first:100,orderBy:{field:TAG_COMMIT_DATE,direction:DESC}){nodes{name
  associatedPullRequests(first:1,states:OPEN){nodes{number}}
  target{...on Commit{oid committedDate messageHeadline author{name} statusCheckRollup{state}}}}}}}"""


class GitHubError(RuntimeError):
    pass


def _gh() -> str:
    exe = shutil.which("gh") or str(Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "GitHub CLI/gh.exe")
    if not Path(exe).exists():
        raise GitHubError("Не найдена программа GitHub CLI (gh)")
    return exe


def api(path: str, body: dict | None = None, method: str = "GET") -> dict | list:
    args = [_gh(), "api", path, "--method", method] + (["--input", "-"] if body is not None else [])
    try:
        r = subprocess.run(args, input=json.dumps(body).encode() if body is not None else None, capture_output=True, timeout=40, creationflags=0x08000000)
    except subprocess.TimeoutExpired:
        raise GitHubError("GitHub не ответил. Попробуйте ещё раз.") from None
    if r.returncode:
        err = r.stderr.decode("utf8", "replace")
        code = (re.search(r"HTTP (\d+)", err) or [0, ""])[1]
        raise GitHubError({
            "401": "Вход в GitHub истёк. Выполните в терминале: gh auth login", "403": "GitHub запретил это действие: ветка защищена или не хватает прав",
            "404": "На GitHub это не найдено", "409": "Есть конфликт: ветки меняют одни и те же строки. Его нужно решить вручную.",
        }.get(code, "Вход в GitHub не выполнен. Выполните в терминале: gh auth login" if "auth login" in err else "GitHub недоступен. Проверьте интернет."))
    return json.loads(r.stdout) if r.stdout.strip() else {}


def _query(query: str, variables: dict) -> dict:
    out = api("graphql", dict(query=query, variables=variables), "POST")
    if out.get("errors") or not (out.get("data") or {}).get("repository"):
        raise GitHubError("Репозиторий не найден на GitHub")
    return out["data"]["repository"]


def check(repo: str) -> str:
    if not REPO.fullmatch(repo or ""):
        raise GitHubError("Неверное имя репозитория")
    return repo


def agent(branch: str, author: str = "") -> str:
    head = re.split(r"[/_-]", branch.lower())[0]
    return AGENTS.get(head) or author or branch.split("/")[0]


def repos() -> list[dict]:
    got = api("user/repos?per_page=100&sort=pushed&affiliation=owner,collaborator")
    return [dict(repo=r["full_name"], private=r["private"], pushed=r["pushed_at"]) for r in got if not r["archived"]]


def inbox(repo: str, base: str | None = None) -> dict:
    """Branches with commits that are not in `base` yet, newest first."""
    owner, name = check(repo).split("/")
    data = _query(REFS, dict(o=owner, n=name))
    if not data["defaultBranchRef"]:
        return dict(repo=repo, base="", branches=[], pending=[], merged=0)
    default = data["defaultBranchRef"]["name"]
    refs = {r["name"]: r for r in data["refs"]["nodes"]}
    base = base if base in refs else default
    work = [r for n, r in refs.items() if n not in (base, default)]
    pending = []
    if work:
        # Branch names travel as variables, never as query text.
        heads = {f"h{i}": r["name"] for i, r in enumerate(work)}
        q = "query($o:String!,$n:String!,$b:String!," + ",".join(f"${h}:String!" for h in heads) + "){repository(owner:$o,name:$n){ref(qualifiedName:$b){"
        q += " ".join(f"{h}:compare(headRef:${h}){{aheadBy behindBy}}" for h in heads) + "}}}"
        cmp = _query(q, dict(heads, o=owner, n=name, b="refs/heads/" + base))["ref"]
        for h, r in zip(heads, work):
            if cmp[h] and cmp[h]["aheadBy"]:
                t, pr = r["target"], r["associatedPullRequests"]["nodes"]
                pending.append(dict(name=r["name"], sha=t["oid"], title=t["messageHeadline"], date=t["committedDate"], agent=agent(r["name"], t["author"]["name"]),
                                    ahead=cmp[h]["aheadBy"], behind=cmp[h]["behindBy"], checks=(t["statusCheckRollup"] or {}).get("state", ""), pr=pr[0]["number"] if pr else None))
    return dict(repo=repo, base=base, branches=sorted(refs), pending=pending, merged=len(work) - len(pending))


def branch(repo: str, base: str, name: str) -> dict:
    """What a branch adds on top of `base`."""
    head, start = _sha(repo, name), _sha(repo, base)
    d = api(f"repos/{check(repo)}/compare/{start}...{head}")
    return dict(name=name, base=base, sha=head, commits=[dict(sha=c["sha"], title=c["commit"]["message"].split("\n")[0]) for c in d["commits"]],
                files=[dict(path=f["filename"], status=f["status"], add=f["additions"], sub=f["deletions"], patch=f.get("patch", "")) for f in d.get("files", [])])


def _sha(repo: str, name: str) -> str:
    from urllib.parse import quote
    return api(f"repos/{check(repo)}/git/ref/heads/{quote(name)}")["object"]["sha"]


def merge(repo: str, base: str, name: str, sha: str) -> str:
    """Merge exactly the commit the user looked at."""
    if _sha(repo, name) != sha:
        raise GitHubError("Агент добавил новые изменения. Обновите список и посмотрите их перед слиянием.")
    out = api(f"repos/{check(repo)}/merges", dict(base=base, head=sha, commit_message=f"Merge {name} into {base}"), "POST")
    return out["sha"] if out else ""
