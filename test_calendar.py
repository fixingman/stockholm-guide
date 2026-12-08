"""Regression tests for the public no-send calendar and accurate dated events."""
import json
import tempfile
import unittest
from pathlib import Path

from build_calendar import build_data, render


def sample():
    source = "https://example.org/events/current"
    return {
        "issue_number": "006",
        "date_range": "29 November–12 December 2026",
        "published_at": "2026-11-29T08:00:00+01:00",
        "top3": [{
            "title": "Evening concert",
            "dates": "Sun 29 Nov · 19:00",
            "event_start": "2026-11-29T19:00:00+01:00",
            "url": source,
            "venue": "An arts space",
            "price": "100 SEK",
            "booking": "Check organizer",
        }],
        "new_discoveries": [{
            "title": "Ongoing design exhibition",
            "dates": "Runs into January",
            "schedule_note": "Open throughout November and December",
            "url": "https://example.org/exhibition",
            "venue": "Museum",
        }],
        "worth_reconsidering": [{
            "title": "A long-running exhibition",
            "dates": "Closes 6 Dec",
            "last_chance": True,
            "event_end": "2026-12-06T17:00:00+01:00",
            "last_chance_source_url": "https://example.org/exhibition/closing",
            "url": "https://example.org/exhibition/closing",
            "final_review": {
                "organizer_source_url": "https://example.org/exhibition/closing",
                "event_status": "scheduled",
                "booking_status": "not_required",
            },
            "venue": "Gallery",
        }],
        "unavailable": [{
            "title": "Unbookable sold out concert",
            "dates": "5 Dec 2026",
            "event_start": "2026-12-05T20:00:00+01:00",
            "url": "https://example.org/soldout",
        }],
    }


class CalendarTests(unittest.TestCase):
    def test_partial_source_calendar_provenance_and_existing_freshness(self):
        from build_calendar import calendar_extra_approved
        from test_editorial_pool_audit import checkpoint_fixture
        with tempfile.TemporaryDirectory() as temp:
            issue, packet, path = checkpoint_fixture(Path(temp))
            entry = issue["calendar_only_events"][0]
            self.assertTrue(calendar_extra_approved(entry, issue, root=Path(temp)))
            issue["published_at"] = "2026-12-10T09:00:00+01:00"
            self.assertFalse(calendar_extra_approved(entry, issue, root=Path(temp)))
            issue["published_at"] = "2026-12-06T09:00:00+01:00"
            issue["research_coverage"]["checkpoint_receipts"].clear()
            self.assertFalse(calendar_extra_approved(entry, issue, root=Path(temp)))

    def test_closing_dates_use_semantic_contrast_tokens(self):
        root = Path(__file__).resolve().parent
        css = (root / "calendar.css").read_text(encoding="utf-8")
        js = (root / "calendar.js").read_text(encoding="utf-8")
        for token in ("--expiry-bg:", "--expiry-hover:", "--expiry-ink:", "--expiry-border:"):
            self.assertIn(token, css)
        for selector in (".fc .fc-expiry", ".tag.closing", ".later-closing-date",
                         ".event-card .when.closing-date"):
            self.assertIn(selector, css)
        self.assertIn('is_closing: true', js)
        self.assertIn('info.event.extendedProps.is_closing ? "fc-expiry"', js)
        self.assertIn('text("span", "later-closing-date", formatDate(closing.date))', js)

    def test_precise_date_flexible_date_and_verified_closing(self):
        d = build_data(sample())
        self.assertEqual(d["event_count"], 3)
        self.assertEqual((d["window_start"], d["window_end"]), ("2026-11-29", "2026-12-12"))
        entries = {x["title"]: x for x in d["events"]}
        self.assertEqual(entries["Evening concert"]["date"], "2026-11-29")
        self.assertEqual(entries["Evening concert"]["time"], "19:00")
        self.assertEqual(entries["Ongoing design exhibition"]["kind"], "flexible")
        self.assertIsNone(entries["Ongoing design exhibition"]["date"])
        self.assertEqual(entries["A long-running exhibition"]["date"], "2026-12-06")
        self.assertEqual(entries["A long-running exhibition"]["kind"], "closing")
        self.assertTrue(entries["A long-running exhibition"]["last_chance"])
        self.assertNotIn("Unbookable sold out concert", entries)

    def test_no_unverified_last_chance_pins_or_just_found_overrides(self):
        issue = sample()
        closing = issue["worth_reconsidering"][0]
        closing["final_review"]["organizer_source_url"] = "https://example.org/different-event"
        d = build_data(issue)
        other = next(x for x in d["events"] if x["title"] == "A long-running exhibition")
        self.assertIsNone(other["date"])
        self.assertFalse(other["last_chance"])
        self.assertEqual(other["kind"], "flexible")

    def test_converts_utc_start_to_stockholm_calendar_date(self):
        issue = sample()
        issue["top3"][0]["event_start"] = "2026-11-28T23:30:00+00:00"
        item = next(x for x in build_data(issue)["events"] if x["section"] == "top3")
        self.assertEqual(item["date"], "2026-11-29")
        self.assertEqual(item["time"], "00:30")

    def test_late_owner_rehearsal_preserves_original_issue_dates(self):
        issue = sample()
        issue["published_at"] = "2026-11-30T08:00:00+01:00"
        issue["window_start"] = "2026-11-29"
        data = build_data(issue)
        self.assertEqual((data["window_start"], data["window_end"]),
                         ("2026-11-29", "2026-12-12"))
        self.assertEqual(data["event_count"], 3)

    def test_invalid_url_omitted_and_script_breakout_is_escaped(self):
        issue = sample()
        issue["new_discoveries"][0]["title"] = '</script><script>alert("danger")</script>'
        issue["top3"][0]["url"] = "javascript:alert(1)"
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "issue.json"
            out = Path(temp) / "calendar.html"
            p.write_text(json.dumps(issue))
            d = render(p, out)
            html = out.read_text()
            self.assertEqual(d["event_count"], 2)
            self.assertNotIn('</script><script>alert', html)
            self.assertIn("calendar.js", html)
            self.assertIn("fullcalendar@6.1.22/index.global.min.js", html)
            self.assertIn('id="fullcalendar"', html)
            self.assertNotIn('id="month-grid"', html)  # No hand-maintained date grid.
            self.assertIn("application/json", html)
            self.assertIn("Official event page", html)

    def test_calendar_uses_newsletter_brand_and_svg_favicon(self):
        root = Path(__file__).resolve().parent
        favicon = root / "assets" / "stockholm-guide-favicon.svg"
        self.assertTrue(favicon.exists(), "Calendar favicon asset missing")
        icon = favicon.read_text(encoding="utf-8")
        self.assertIn("<svg", icon)
        self.assertIn('viewBox="0 0 64 64"', icon)
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "sample.json"
            output = Path(temp) / "calendar.html"
            source.write_text(json.dumps(sample()))
            render(source, output)
            html = output.read_text()
        self.assertIn('rel="icon" type="image/svg+xml"', html)
        self.assertIn("./assets/stockholm-guide-favicon.svg", html)
        self.assertIn('class="section-band"', html)
        self.assertIn('class="brand"', html)
        self.assertIn('id="fullcalendar"', html)
        self.assertIn('id="filters"', html)
        self.assertIn('id="search"', html)

    def test_verified_source_leads_appear_in_calendar_even_when_not_emailed(self):
        issue = sample()
        url = "https://example.org/events/hidden-gem"
        issue["research_coverage"] = {"source_scans": [{
            "source_id": "independent-venue",
            "status": "reviewed_leads",
            "candidate_urls": [url],
        }]}
        extra = {
            "source_id": "independent-venue",
            "title": "Hidden gem performance",
            "dates": "3 December at 20:00",
            "venue": "Independent venue",
            "url": url,
            "event_start": "2026-12-03T20:00:00+01:00",
            "final_review": {
                "checked_at": "2026-11-29T07:00:00+01:00",
                "organizer_source_url": url,
                "event_status": "scheduled",
                "booking_status": "unknown",
            },
        }
        issue["calendar_only_events"] = [extra]
        data = build_data(issue)
        self.assertEqual(data["event_count"], 4)
        match = next(x for x in data["events"] if x["title"] == "Hidden gem performance")
        self.assertEqual(match["date"], "2026-12-03")
        self.assertEqual(match["section"], "calendar_only_events")

        # A raw crawl result, even one with plausible date/title, never
        # becomes a public event without a matching original-page review.
        issue["research_coverage"]["source_scans"][0]["status"] = "NOT_REVIEWED"
        self.assertEqual(build_data(issue)["event_count"], 3)
        issue["research_coverage"]["source_scans"][0]["status"] = "reviewed_leads"
        extra["final_review"]["organizer_source_url"] = "https://example.org/events/other"
        self.assertEqual(build_data(issue)["event_count"], 3)
        extra["final_review"]["organizer_source_url"] = url
        extra["final_review"]["event_status"] = "cancelled"
        self.assertEqual(build_data(issue)["event_count"], 3)

    def test_calendar_extra_must_be_within_issue_window_and_fresh(self):
        issue = sample()
        url = "https://example.org/events/future"
        issue["research_coverage"] = {"source_scans": [{
            "source_id": "venue", "status": "reviewed_leads", "candidate_urls": [url],
        }]}
        issue["calendar_only_events"] = [{
            "source_id": "venue", "title": "Far away", "dates": "January",
            "venue": "Venue", "url": url,
            "event_start": "2027-01-15T12:00:00+01:00",
            "final_review": {
                "checked_at": "2026-11-29T07:00:00+01:00",
                "organizer_source_url": url, "event_status": "scheduled",
            },
        }]
        self.assertEqual(build_data(issue)["event_count"], 3)
        issue["calendar_only_events"][0]["event_start"] = "2026-12-03T12:00:00+01:00"
        issue["calendar_only_events"][0]["final_review"]["checked_at"] = "2026-11-20T07:00:00+01:00"
        self.assertEqual(build_data(issue)["event_count"], 3)

    def test_real_issue007_calendar_schedule(self):
        repo = Path(__file__).resolve().parent
        issue = json.loads((repo / "issues/current.json").read_text())
        if issue.get("issue_number") != "007":
            self.skipTest("Issue 007 no longer current")
        result = build_data(issue)
        rows = {e["title"]: e for e in result["events"]}
        self.assertEqual(result["event_count"], sum(len(issue.get(k, [])) for k in ("top3", "new_discoveries", "worth_reconsidering", "calendar_only_events")))
        self.assertTrue(all(e["date"] or e["range_start"] for e in result["events"]))
        self.assertEqual(len(rows["Desire Paths"]["sessions"]), 5)
        self.assertEqual(len(rows["Långtifrån var det en Ö — Anna Pehrsson"]["sessions"]), 2)
        self.assertEqual(rows["Aerpiemaahtoe"]["last_open_day"], "2026-12-13")
        self.assertEqual(rows["Aerpiemaahtoe"]["exhibition_close_date"], "2027-02-14")
        self.assertTrue(rows["Aerpiemaahtoe"]["last_chance"])
        self.assertEqual(rows["Monir Shahroudy Farmanfarmaian: Tehran/New York"]["visit_window"]["end"], "2027-02-28")
        self.assertTrue(all(e["date"] or e["range_start"] for e in rows.values() if e["section"] == "top3"))

    def test_public_issue_renders_and_every_dated_card_has_source(self):
        repo = Path(__file__).resolve().parent
        current = repo / "issues" / "current.json"
        if not current.exists():
            self.skipTest("No current issue found")
        with tempfile.TemporaryDirectory() as temp:
            d = render(current, Path(temp) / "calendar.html")
        self.assertGreaterEqual(d["event_count"], 3)
        self.assertEqual(sum(e["section"] == "top3" for e in d["events"]), 3)
        self.assertTrue(all(e["url"].startswith("https://") for e in d["events"]))
        self.assertFalse(any(e["section"] == "unavailable" for e in d["events"]))
        self.assertTrue(all(e["date"] is None or len(e["date"]) == 10 for e in d["events"]))


if __name__ == "__main__":
    unittest.main()
