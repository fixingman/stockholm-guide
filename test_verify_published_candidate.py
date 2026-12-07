import copy
import unittest
from payload_integrity import html_digest
from verify_published_candidate import verify
from test_release_authorization import fixture


class PublishedCandidateTests(unittest.TestCase):
    def setUp(self):
        self.issue, self.manifest, _ = fixture()
        self.issue.update(issue_number="008", window_start="2026-12-13",
                          window_end="2026-12-26", release_mode="production",
                          rehearsal=False, visual_test=False)
        self.html = "<html>sealed exact candidate</html>"
        digest = html_digest(self.html)
        self.manifest.update(issue_number="008", source_commit_sha="a"*40, html_sha256=digest)
        self.history = {"records": [{"issue_number":"008", "window_start":"2026-12-13",
                        "window_end":"2026-12-26", "source_commit_sha":"a"*40,
                        "html_sha256":digest, "delivery_verified":True, "artifact_commit_sha":"e"*40}]}
        self.client = {"ok":True,"html_sha256":digest,"browser_scenarios":[
            {"width":w,"scheme":s,"ok":True} for w in (320,390,650) for s in ("light","dark")]}
        self.visual = {"ok":True,"html_sha256":digest,"visual_scenarios":[
            {"width":w,"scheme":s,"ok":True} for w,s in ((390,"light"),(390,"dark"),(650,"light"))]}

    def check(self, **kw):
        args = dict(current=copy.deepcopy(self.issue), candidate=self.issue,
                    manifest=self.manifest, history=self.history, html=self.html,
                    client_qa=self.client, visual_qa=self.visual, artifact_commit_sha="e"*40)
        args.update(kw)
        return verify(**args)

    def test_exact_delivered_candidate_reuses_bytes(self):
        self.assertEqual(self.check(), [])

    def test_no_history_or_wrong_digest_blocks_publication(self):
        self.assertTrue(self.check(history={"records":[]}))
        self.history["records"][0]["html_sha256"]="b"*64
        self.assertTrue(self.check())

    def test_changed_issue_or_html_blocks_publication(self):
        self.assertTrue(self.check(current=dict(self.issue, intro="changed")))
        self.assertTrue(self.check(html=self.html+"changed"))

    def test_duplicate_delivery_history_blocks(self):
        self.history["records"].append(copy.deepcopy(self.history["records"][0]))
        self.assertTrue(self.check())

    def test_moving_candidate_branch_does_not_replace_pinned_delivery(self):
        self.assertTrue(self.check(artifact_commit_sha="f"*40))
        self.assertEqual(self.check(artifact_commit_sha="e"*40), [])

    def test_smoke_is_never_publication(self):
        self.manifest["release_channel"]="smoke"
        self.assertTrue(self.check())


if __name__ == "__main__":
    unittest.main()
