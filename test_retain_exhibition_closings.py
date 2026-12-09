"""Long-running exhibition closures must outlive their original issue without ICS clutter."""
import json
import tempfile
import unittest
from pathlib import Path

from build_calendar import build_data, render
from calendar_ical import ical_bytes
from retain_exhibition_closings import update_archive


class RetainedExhibitionClosingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.issue = json.loads((Path(__file__).parent / "tests/fixtures/calendar-issue005.json").read_text())

    def test_retains_verified_far_future_exhibition_closings(self):
        archive = update_archive(self.issue)
        endings = {entry["title"]: entry["close_date"] for entry in archive["closings"]}
        self.assertEqual(
            endings["Pepparkakshus 2026 — Gingerbread architecture of the future"],
            "2027-01-10"
        )
        self.assertEqual(
            endings["Women Behind the Camera, 1848–1968 — exhibition opening"],
            "2027-04-11"
        )
        self.assertGreaterEqual(len(endings), 2)
        self.assertTrue(all(entry["last_verified_at"] for entry in archive["closings"]))

    def test_future_closings_appear_as_one_day_website_pins_and_subscriptions(self):
        current = build_data(self.issue)
        endings = {x["title"]: x for x in current["future_closings"]}
        self.assertEqual(endings[
            "Pepparkakshus 2026 — Gingerbread architecture of the future"]["date"],
            "2027-01-10")
        self.assertTrue(all(x["date"] > current["window_end"] for x in current["future_closings"]))
        self.assertTrue(all(x["origin_event_id"] for x in current["future_closings"]))
        feed = ical_bytes(current["events"], current["published_at"])
        self.assertIn(b"DTSTART;VALUE=DATE:20270110", feed)
        self.assertIn(b"DTSTART;VALUE=DATE:20270411", feed)

    def test_later_edition_still_shows_prior_closings_after_current_items_change(self):
        archived = update_archive(self.issue)
        next_issue = {
            "issue_number": "006",
            "published_at": "2026-12-06T10:00:00+01:00",
            "date_range": "6–19 December 2026",
            "top3": [], "new_discoveries": [], "worth_reconsidering": [],
            "calendar_only_events": []
        }
        future = build_data(next_issue, archived_closings=archived["closings"])
        self.assertEqual(len(future["events"]), 0)
        self.assertEqual(len(future["future_closings"]), 2)
        self.assertTrue(all(x["archive"] for x in future["future_closings"]))
        self.assertTrue(all(x.get("last_verified") for x in future["future_closings"]))
        # Stable, official links are retained even when old issue is gone.
        self.assertTrue(all(x["url"].startswith("https://") for x in future["future_closings"]))
        feed = ical_bytes(future["events"], future["published_at"], closings=future["subscription_closings"])
        self.assertIn(b"DTSTART;VALUE=DATE:20270110", feed)
        self.assertIn(b"DTSTART;VALUE=DATE:20270411", feed)
        # When the retained closing enters the new edition, it must still be subscribed.
        next_issue["published_at"] = "2027-01-03T10:00:00+01:00"
        next_issue["date_range"] = "3–16 January 2027"
        future = build_data(next_issue, archived_closings=archived["closings"])
        feed = ical_bytes(future["events"], future["published_at"], closings=future["subscription_closings"])
        self.assertIn(b"DTSTART;VALUE=DATE:20270110", feed)
        self.assertEqual(feed.count(b"DTSTART;VALUE=DATE:20270110"), 1)

    def test_current_and_retained_closings_deduplicate_and_preserve_uid(self):
        archive = update_archive(self.issue)
        current = build_data(self.issue, archived_closings=archive["closings"])
        raw = ical_bytes(current["events"], current["published_at"], closings=current["subscription_closings"])
        self.assertEqual(raw.count(b"DTSTART;VALUE=DATE:20270411"), 1)
        original = next(b for b in raw.split(b"BEGIN:VEVENT") if b"DTSTART;VALUE=DATE:20270411" in b)
        future = build_data({"issue_number": "006", "published_at": "2026-12-06T10:00:00+01:00", "date_range": "6–19 December 2026"}, archived_closings=archive["closings"])
        carried = ical_bytes(future["events"], future["published_at"], closings=future["subscription_closings"])
        carried = next(b for b in carried.split(b"BEGIN:VEVENT") if b"DTSTART;VALUE=DATE:20270411" in b)
        self.assertEqual(next(x for x in original.splitlines() if x.startswith(b"UID:")), next(x for x in carried.splitlines() if x.startswith(b"UID:")))

    def test_theatre_run_does_not_become_exhibition_closing(self):
        import copy
        issue = copy.deepcopy(self.issue)
        url = "https://example.com/organizer/romeo-and-juliet"
        issue["new_discoveries"].append({
            "title": "Long-running theater production",
            "url": url,
            "venue": "A Stockholm theater",
            "dates": "Dec 4 onward, multiple performances",
            "schedule_note": "Performances 4 Dec 2026–31 Jan 2027",
            "event_start": "2026-12-04T19:00:00+01:00",
            "experience_type": "performance",
            "final_review": {
                "checked_at": issue["published_at"],
                "organizer_source_url": url,
                "event_status": "scheduled",
                "booking_status": "unknown"
            }
        })
        data = build_data(issue)
        self.assertNotIn(
            url, {row["url"] for row in data["future_closings"]})
        archive = update_archive(issue)
        self.assertNotIn(
            url, {row["url"] for row in archive["closings"]})

    def test_cancelled_and_expired_closings_are_removed(self):
        archived = update_archive(self.issue)
        closing = archived["closings"][0]
        next_issue = {
            "issue_number": "006", "published_at": "2026-12-06T10:00:00+01:00",
            "top3": [], "new_discoveries": [{
                "title": closing["title"], "url": closing["url"],
                "final_review": {
                    "organizer_source_url": closing["url"], "event_status": "cancelled"
                },
            }], "worth_reconsidering": [], "calendar_only_events": []
        }
        result = update_archive(next_issue, archived)
        self.assertNotIn(closing["url"], {x["url"] for x in result["closings"]})
        next_issue["new_discoveries"] = []
        next_issue["published_at"] = "2027-05-01T10:00:00+02:00"
        result = update_archive(next_issue, archived)
        self.assertEqual(result["closings"], [])

    def test_archived_markers_render_and_javascript_controls_exist(self):
        archive = update_archive(self.issue)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "issue.json").write_text(json.dumps(self.issue))
            (root / "archive.json").write_text(json.dumps(archive))
            page = root / "calendar.html"
            data = render(root / "issue.json", page, archive_file=root / "archive.json")
            html = page.read_text()
            self.assertEqual(data["event_count"], 24)
            self.assertIn('"future_closings"', html)
            self.assertIn('id="later-closing-list"', html)
            self.assertIn("2027-04-11", html)


if __name__ == "__main__":
    unittest.main()
