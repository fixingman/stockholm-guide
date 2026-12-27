import json
import unittest
from delivery_history import project, merge
from test_release_authorization import fixture

class DeliveryHistoryTests(unittest.TestCase):
    def setUp(self):
        self.issue, self.manifest, receipt = fixture()
        self.issue.update(issue_number="007",window_start="2026-12-06",window_end="2026-12-19",
                          release_mode="owner_only",rehearsal=True,visual_test=True,
                          top3=[{"title":str(n),"url":f"https://example.org/event{n}"} for n in range(3)])
        self.manifest.update(issue_number="007",release_channel="smoke",source_commit_sha="a"*40,html_sha256="b"*64)
        receipt.update(issue_number="007",source_commit_sha="a"*40,html_sha256="b"*64,
                       received_html_sha256="b"*64,inbox_label_verified=True)
        self.private={"owner":"owner@example.org","receipt":receipt}
        self.owner={"records":[]}
        self.featured={"history":[],"top3":[]}

    def test_owner_revisions_record_two_deliveries_but_three_features(self):
        first=project(self.issue,self.manifest,self.private)
        result=merge(first,self.owner,self.featured)
        self.assertEqual(result,merge(first,result["owner_history"],result["featured_history"],result["production_history"]))
        self.manifest.update(source_commit_sha="c"*40,html_sha256="d"*64)
        self.private["receipt"].update(source_commit_sha="c"*40,html_sha256="d"*64,received_html_sha256="d"*64)
        second=project(self.issue,self.manifest,self.private)
        result=merge(second,result["owner_history"],result["featured_history"],result["production_history"])
        self.assertEqual(len(result["owner_history"]["records"]),2)
        self.assertEqual(len(result["featured_history"]["top3"]),3)
        public=json.dumps(result)
        self.assertNotIn("owner@example.org",public)
        self.assertNotIn("sent-id",public)

    def test_inbox_and_exact_digest_required(self):
        self.private["receipt"]["inbox_label_verified"]=False
        with self.assertRaises(ValueError):project(self.issue,self.manifest,self.private)
        self.private["receipt"]["inbox_label_verified"]=True
        self.private["receipt"]["received_html_sha256"]="wrong"
        with self.assertRaises(ValueError):project(self.issue,self.manifest,self.private)

    def test_issue008_receipt_requires_immutable_candidate_commit(self):
        self.issue.update(issue_number="008", release_mode="production", rehearsal=False, visual_test=False)
        self.manifest.update(issue_number="008", release_channel="production")
        self.private.update(production_authorized=True, approved_bcc=["subscriber@example.org"])
        self.private["receipt"].update(issue_number="008", sent_label_verified=True,
            sent_html_sha256="b"*64, subject="Stockholm Guide", bcc=["subscriber@example.org"])
        with self.assertRaises(ValueError):
            project(self.issue,self.manifest,self.private)
        self.private["receipt"]["artifact_commit_sha"]="e"*40
        result=project(self.issue,self.manifest,self.private)
        self.assertEqual(result["record"]["artifact_commit_sha"],"e"*40)
        self.assertNotIn("subscriber@example.org",json.dumps(result))

    def test_production_staging_is_verified_but_not_smoke_or_production(self):
        self.issue.update(issue_number="010", release_mode="production", rehearsal=False, visual_test=False)
        self.manifest.update(issue_number="010", release_channel="production")
        self.private["production_staging"]=True
        self.private["receipt"].update(issue_number="010", artifact_commit_sha="e"*40)
        projected=project(self.issue,self.manifest,self.private)
        result=merge(projected,self.owner,self.featured)
        self.assertEqual(projected["channel"],"production-staging")
        self.assertEqual(result["owner_history"]["production_staging_records"][0]["artifact_commit_sha"],"e"*40)
        self.assertEqual(result["owner_history"]["records"],[])
        self.assertEqual(result["production_history"]["records"],[])
        self.assertEqual(result["featured_history"],self.featured)
        self.assertEqual(result,merge(projected,result["owner_history"],result["featured_history"],result["production_history"]))
        self.assertNotIn("owner@example.org",json.dumps(result))
        self.private["receipt"]["bcc"]=["subscriber@example.org"]
        with self.assertRaises(ValueError):project(self.issue,self.manifest,self.private)
        self.private["receipt"]["bcc"]=[]
        self.private["receipt"]["inbox_label_verified"]=False
        with self.assertRaises(ValueError):project(self.issue,self.manifest,self.private)
        self.private["receipt"]["inbox_label_verified"]=True
        self.private["receipt"].pop("artifact_commit_sha")
        with self.assertRaises(ValueError):project(self.issue,self.manifest,self.private)

    def test_production_receipt_recovery_is_separate_and_conflicts_block(self):
        self.issue.update(release_mode="production",rehearsal=False)
        self.manifest["release_channel"]="production"
        self.private.update(production_authorized=True,approved_bcc=["subscriber@example.org"])
        self.private["receipt"].update(sent_label_verified=True,sent_html_sha256="b"*64,
                                       subject="Stockholm Guide",bcc=["subscriber@example.org"])
        first=project(self.issue,self.manifest,self.private)
        result=merge(first,self.owner,self.featured)
        self.assertEqual(len(result["production_history"]["records"]),1)
        self.assertEqual(len(result["owner_history"]["records"]),0)
        self.assertEqual(result,merge(first,result["owner_history"],result["featured_history"],result["production_history"]))
        self.private["receipt"]["bcc"]=["other@example.org"]
        with self.assertRaises(ValueError):project(self.issue,self.manifest,self.private)
        self.private["receipt"]["bcc"]=["subscriber@example.org"]
        self.manifest.update(source_commit_sha="c"*40,html_sha256="d"*64)
        self.private["receipt"].update(source_commit_sha="c"*40,html_sha256="d"*64,sent_html_sha256="d"*64)
        second=project(self.issue,self.manifest,self.private)
        with self.assertRaises(ValueError):merge(second,result["owner_history"],result["featured_history"],result["production_history"])

if __name__=="__main__":
    unittest.main()
