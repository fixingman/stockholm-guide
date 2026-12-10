import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from evidence_pilot import digest, persist, read_record, reusable, urls_for, capture_targets, DETAIL_URLS

class PilotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.at = datetime(2026,12,10,14,0,tzinfo=timezone.utc)
        self.url = "https://example.com/events"

    def record(self, status="captured"):
        return dict(source_id="fixture", url=self.url, observed_at=self.at.isoformat(),
                    status=status, coverage_complete=False)

    def test_persistence_resume_and_age(self):
        p = persist(self.record(), root=self.root, push=False)
        self.assertEqual(read_record(p), self.record())
        self.assertEqual(reusable(p.parent.glob("*.json"), self.url, self.at), p)
        self.assertIsNone(reusable(p.parent.glob("*.json"), self.url, self.at+timedelta(hours=7)))
        with self.assertRaises(FileExistsError):
            persist(self.record(), root=self.root, push=False)

    def test_failed_attempt_not_reused(self):
        p = persist(self.record("failed"), root=self.root, push=False)
        self.assertIsNone(reusable(p.parent.glob("*.json"), self.url, self.at))

    def test_corruption_rejected(self):
        p = persist(self.record(), root=self.root, push=False)
        p.write_text(p.read_text().replace("captured", "edited"))
        with self.assertRaises(ValueError):
            read_record(p)

    def test_detail_targets_are_explicit_and_deduped(self):
        row={"id":"fylkingen","official_calendar_url":self.url}
        self.assertEqual(capture_targets(row),[self.url])
        self.assertEqual(capture_targets(row,True),[self.url]+DETAIL_URLS["fylkingen"])
        self.assertEqual(len(set(capture_targets(row,True))),len(capture_targets(row,True)))

    def test_all_configured_listings(self):
        row={"official_calendar_url":self.url,
             "official_calendar_en_url":self.url,
             "organizer_ticket_calendar_url":"https://example.com/tickets",
             "additional_discovery_urls":["https://example.com/extra"]}
        self.assertEqual(len(urls_for(row)),3)

if __name__ == "__main__":
    unittest.main()
