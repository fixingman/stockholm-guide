"""The deployment must reject stale or mismatched calendar subscription artifacts."""
import copy
import unittest
from build_calendar import build_data
from calendar_ical import ical_bytes
from calendar_release_check import extract_calendar_data, validate_calendar
from test_calendar import sample


class CalendarReleaseTests(unittest.TestCase):
    def setUp(self):
        self.issue = sample()
        self.data = build_data(self.issue)
        self.feed = ical_bytes(self.data['events'], self.data['published_at'])

    def test_calendar_and_feed_accept_current_content_without_historical_titles(self):
        self.assertEqual(validate_calendar(self.issue, self.data, self.feed), [])

    def test_same_issue_number_does_not_hide_an_old_revision(self):
        older = copy.deepcopy(self.data)
        older['published_at'] = '2026-11-28T08:00:00+01:00'
        self.assertTrue(validate_calendar(self.issue, older, self.feed))

    def test_omitted_calendar_only_or_newsletter_event_blocks_deployment(self):
        incomplete = copy.deepcopy(self.data)
        incomplete['events'].pop()
        incomplete['event_count'] -= 1
        self.assertTrue(validate_calendar(self.issue, incomplete))

    def test_featured_title_present_but_not_scheduled_is_rejected(self):
        broken = copy.deepcopy(self.data)
        top = next(e for e in broken["events"] if e["section"] == "top3")
        top["date"] = None
        self.assertTrue(any("Top Pick has no calendar date" in e for e in validate_calendar(self.issue, broken)))

    def test_old_or_edited_subscription_feed_blocks_deployment(self):
        self.assertTrue(validate_calendar(self.issue, self.data, self.feed.replace(b'Evening concert', b'Old concert')))
        self.assertTrue(validate_calendar(self.issue, self.data, ical_bytes([], self.data['published_at'])))

    def test_late_calendar_opens_in_remaining_window_without_rewriting_review_scope(self):
        self.issue['window_start'] = '2026-11-29'
        self.issue['late_scope_starts'] = '2026-12-02'
        data = build_data(self.issue)
        self.assertEqual(data['display_start'], '2026-12-02')
        self.assertEqual(data['window_start'], '2026-11-29')
        self.issue['late_scope_starts'] = '2027-01-01'
        with self.assertRaises(ValueError):
            build_data(self.issue)

    def test_embedded_data_parser_reads_only_calendar_payload(self):
        import json
        html = '<script>ignored</script><script id="calendar-data" type="application/json">' + json.dumps(self.data) + '</script>'
        self.assertEqual(extract_calendar_data(html), self.data)
