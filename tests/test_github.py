import sys, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from projmap import github as G

def ref(name, sha, state="SUCCESS"):
    return dict(name=name, associatedPullRequests=dict(nodes=[]), target=dict(oid=sha, committedDate="2026-12-01T00:00:00Z", messageHeadline="t " + name, author=dict(name="dok1o"), statusCheckRollup=state and dict(state=state)))

class GitHub(unittest.TestCase):
    def test_inbox_shows_only_unmerged_branches(self):
        refs = dict(defaultBranchRef=dict(name="main"), refs=dict(nodes=[ref("main", "m"), ref("dev", "d"), ref("arena/a", "1", None), ref("codex/b", "2")]))
        cmp = dict(ref=dict(h0=dict(aheadBy=2, behindBy=1), h1=dict(aheadBy=0, behindBy=5)))
        with mock.patch.object(G, "api", side_effect=[dict(data=dict(repository=refs)), dict(data=dict(repository=cmp))]) as api:
            r = G.inbox("me/x", "dev")
        self.assertEqual(([b["name"] for b in r["pending"]], r["merged"], r["base"]), (["arena/a"], 1, "dev"))
        self.assertEqual((r["pending"][0]["agent"], r["pending"][0]["checks"]), ("Arena", ""))
        self.assertNotIn("arena/a", api.call_args[0][1]["query"])
    def test_merge_takes_only_the_seen_commit(self):
        with mock.patch.object(G, "api", side_effect=[dict(object=dict(sha="new"))]) as api:
            with self.assertRaises(G.GitHubError): G.merge("me/x", "dev", "arena/a", "old")
            self.assertEqual(api.call_count, 1)
        with mock.patch.object(G, "api", side_effect=[dict(object=dict(sha="old")), dict(sha="merged")]) as api:
            self.assertEqual(G.merge("me/x", "dev", "arena/a", "old"), "merged")
            self.assertEqual(api.call_args[0][0], "repos/me/x/merges"); self.assertEqual((api.call_args[0][1]["head"], api.call_args[0][1]["base"]), ("old", "dev"))
    def test_bad_repository_names(self):
        for r in ("", "x", "a/b/c", "a/b?x=1", "../x", "--help"):
            with self.assertRaises(G.GitHubError): G.check(r)

if __name__ == "__main__": unittest.main()
