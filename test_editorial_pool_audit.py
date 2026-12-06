"""Regression for source-to-event-to-output completeness, not merely 49 row count."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from editorial_pool_audit import audit
from source_coverage import audit as coverage_audit

def event(url, **kw):
    return dict(url=url, title="An event", source_id="venue", verification_status="verified_eligible", **kw)



def checkpoint_fixture(root, *, unresolved=False):
    at = "2026-12-06T08:00:00+01:00"
    scope = dict(issue_number="007", window_start="2026-12-06", window_end="2026-12-19")
    entry = dict(url="https://venue.test/a", title="Original event", source_id="venue",
                 dates="11 Dec 18:00", venue="Venue", price="Free",
                 description="Original public performance", booking="Free entry",
                 event_start="2026-12-11T18:00:00+01:00",
                 final_review=dict(checked_at=at, organizer_source_url="https://venue.test/a",
                                   event_status="scheduled", booking_status="not_required"))
    issue = dict(scope, published_at="2026-12-06T09:00:00+01:00", top3=[],
                 new_discoveries=[], worth_reconsidering=[], calendar_only_events=[entry],
                 research_coverage=dict(source_scans=[], eligible_verified_events=[
                     dict(url=entry["url"], title=entry["title"], source_id="venue",
                          verification_status="verified_eligible")], checkpoint_receipts={}),
                 review_progress=dict(index_checks={"venue": {"unresolved_relevant_leads": [
                     "https://venue.test/events"]}}))
    packet = dict(scope, source_id="venue", checked_at=at,
                  listing_pages=["https://venue.test/events"],
                  leads=[dict(url=entry["url"], finding="Original organizer confirms time and free entry.")],
                  unresolved_relevant_leads=[entry["url"]] if unresolved else ["https://venue.test/events"],
                  resolved_urls=[] if unresolved else [entry["url"]], events=[copy.deepcopy(entry)])
    path = "research/checkpoints/007-2026-12-06-to-2026-12-19/venue/01.json"
    write_packet(root, issue, path, packet)
    return issue, packet, path


def write_packet(root, issue, path, packet):
    target = Path(root) / path
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(packet).encode()
    target.write_bytes(raw)
    issue["research_coverage"]["checkpoint_receipts"][path] = dict(
        sha256=hashlib.sha256(raw).hexdigest(), source_id=packet["source_id"],
        checked_at=packet["checked_at"], full_review_submitted=False)


class PoolAuditTests(unittest.TestCase):
    def fixture(self):
        a, b = event("https://venue.test/a"), event("https://venue.test/b")
        return {
            "research_coverage": {"eligible_verified_events": [a,b], "source_scans": [{"source_id": "venue", "status": "reviewed_leads", "candidate_urls": [a["url"], b["url"]]}]},
            "top3": [a], "new_discoveries": [],
            "worth_reconsidering": [], "calendar_only_events": [b],
        }

    def test_reviewed_eligible_pool_reconciles_all_outputs(self):
        self.assertTrue(audit(self.fixture())["ok"])

    def test_rejects_hidden_eligible_discovery(self):
        x = self.fixture()
        x["calendar_only_events"] = []
        self.assertFalse(audit(x)["ok"])
        self.assertEqual(len(audit(x)["missing_from_outputs"]), 1)

    def test_rejects_copied_owner_test_and_missing_calendar_only(self):
        x = self.fixture()
        old = {"top3": x["top3"], "new_discoveries": [], "worth_reconsidering": [],
               "calendar_only_events": x["calendar_only_events"]}
        self.assertFalse(audit(x, comparison=old)["ok"])
        self.assertIn("reuses ALL", " ".join(audit(x, comparison=old)["errors"]))
        x["calendar_only_events"] = []
        self.assertFalse(audit(x, comparison=old)["ok"])

    def test_49_source_records_do_not_substitute_for_verified_events(self):
        x = self.fixture()
        x["research_coverage"] = {"source_scans": [{"source_id": str(i)} for i in range(49)]}
        self.assertFalse(audit(x)["ok"])

    def test_rejects_unverified_pool_entries(self):
        x = self.fixture()
        x["research_coverage"]["eligible_verified_events"][0]["verification_status"] = "raw_http_lead"
        self.assertFalse(audit(x)["ok"])

    def test_rejects_duplicate_urls_in_email_and_calendar(self):
        x = self.fixture()
        x["new_discoveries"] = [event("https://venue.test/b")]
        self.assertFalse(audit(x)["ok"])

class IndependentEventEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.issue, self.packet, self.path = checkpoint_fixture(self.root)

    def test_exact_checkpoint_passes_without_counting_a_source(self):
        self.assertTrue(audit(self.issue, root=self.root)["ok"])
        reg = {"sources": [{"id": "venue", "official_calendar_url": "https://venue.test/events"}]}
        coverage = coverage_audit(self.issue, reg, strict=True)
        self.assertEqual(coverage["reviewed_count"], 0)
        self.assertEqual(self.issue["research_coverage"]["source_scans"], [])

    def test_no_receipt_or_tampered_packet_fails(self):
        receipt = self.issue["research_coverage"]["checkpoint_receipts"].pop(self.path)
        self.assertFalse(audit(self.issue, root=self.root)["ok"])
        self.issue["research_coverage"]["checkpoint_receipts"][self.path] = receipt
        (self.root / self.path).write_text("{}")
        self.assertFalse(audit(self.issue, root=self.root)["ok"])

    def test_raw_lead_without_event_fails_even_with_valid_hash(self):
        self.packet["events"] = []
        write_packet(self.root, self.issue, self.path, self.packet)
        self.assertFalse(audit(self.issue, root=self.root)["ok"])

    def test_wrong_window_and_source_fail(self):
        self.packet["window_end"] = "2026-12-05"
        write_packet(self.root, self.issue, self.path, self.packet)
        self.assertFalse(audit(self.issue, root=self.root)["ok"])
        self.packet["window_end"] = self.issue["window_end"]
        self.packet["source_id"] = "other"
        write_packet(self.root, self.issue, self.path, self.packet)
        self.assertFalse(audit(self.issue, root=self.root)["ok"])

    def test_unresolved_event_requires_later_exact_resolution(self):
        self.issue, self.packet, self.path = checkpoint_fixture(self.root, unresolved=True)
        self.assertFalse(audit(self.issue, root=self.root)["ok"])
        later = copy.deepcopy(self.packet)
        later["checked_at"] = "2026-12-06T08:30:00+01:00"
        later["events"] = []
        later["unresolved_relevant_leads"] = []
        later["resolved_urls"] = [self.packet["events"][0]["url"]]
        write_packet(self.root, self.issue, self.path.replace("01.json", "02.json"), later)
        self.assertTrue(audit(self.issue, root=self.root)["ok"])
        self.issue["review_progress"]["index_checks"]["venue"]["unresolved_relevant_leads"] = later["resolved_urls"]
        self.assertFalse(audit(self.issue, root=self.root)["ok"])

    def test_cancelled_sold_out_wrong_url_or_changed_date_fails(self):
        original = copy.deepcopy(self.issue["calendar_only_events"][0])
        for key, value in (("event_status", "cancelled"), ("booking_status", "sold_out"),
                           ("organizer_source_url", "https://venue.test/other"),
                           ("checked_at", "2026-12-05T08:00:00+01:00")):
            with self.subTest(key=key):
                entry = copy.deepcopy(original)
                entry["final_review"][key] = value
                self.issue["calendar_only_events"] = [entry]
                self.assertFalse(audit(self.issue, root=self.root)["ok"])
        self.issue["calendar_only_events"] = [copy.deepcopy(original)]
        self.issue["calendar_only_events"][0]["event_start"] = "2026-12-12T18:00:00+01:00"
        self.assertFalse(audit(self.issue, root=self.root)["ok"])

    def test_contradictory_full_scan_is_not_bypassed(self):
        self.issue["research_coverage"]["source_scans"] = [
            {"source_id": "venue", "status": "reviewed_no_fit", "candidate_urls": []}]
        self.assertFalse(audit(self.issue, root=self.root)["ok"])

    def test_partial_provenance_does_not_hide_omissions_or_duplicates(self):
        entry = self.issue["calendar_only_events"][0]
        self.issue["calendar_only_events"] = []
        self.assertFalse(audit(self.issue, root=self.root)["ok"])
        self.issue["calendar_only_events"] = [entry]
        self.issue["new_discoveries"] = [entry]
        self.assertFalse(audit(self.issue, root=self.root)["ok"])


if __name__ == "__main__":
    unittest.main()
