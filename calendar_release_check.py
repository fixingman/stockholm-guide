"""Check that public calendar HTML and subscriptions represent the same edition.

No network, email, private recipients, or assumptions about last week's titles.
"""
import argparse
import json
from html.parser import HTMLParser
from pathlib import Path
from calendar_ical import ical_bytes, subscription_counts
from build_calendar import calendar_schedule, verified_sessions, verified_visit_window


class CalendarDataParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.chunks = []

    def handle_starttag(self, tag, attrs):
        self.active = tag == 'script' and dict(attrs).get('id') == 'calendar-data'

    def handle_endtag(self, tag):
        if tag == 'script':
            self.active = False

    def handle_data(self, text):
        if self.active:
            self.chunks.append(text)


def extract_calendar_data(html):
    parser = CalendarDataParser()
    parser.feed(html)
    return json.loads(''.join(parser.chunks))


def validate_calendar(issue, data, feed=None):
    errors = []
    for key in ('issue_number', 'date_range', 'published_at'):
        if data.get(key) != issue.get(key):
            errors.append('Published calendar differs from canonical ' + key)
    expected = {(section, e['url'])
                for section in ('top3', 'new_discoveries', 'worth_reconsidering', 'calendar_only_events')
                for e in issue.get(section, [])}
    events = data.get('events', [])
    actual = {(e.get('section'), e.get('url')) for e in events}
    if actual != expected or len(events) != len(expected):
        errors.append('Calendar does not contain every canonical eligible event exactly once')
    # Membership alone previously passed even when real scheduled picks
    # were omitted from the month view and feed.
    normalized = calendar_schedule(issue)
    by_key = {(e.get("section"), e.get("url")): e for e in events}
    for section in ("top3", "new_discoveries", "worth_reconsidering", "calendar_only_events"):
        for row in normalized.get(section, []):
            item = by_key.get((section, row.get("url")), {})
            if section == "top3" and not (item.get("date") or item.get("range_start")):
                errors.append("Top Pick has no calendar date or verified range: " + row["url"])
            sessions = verified_sessions(row)
            if len(sessions) > 1 and (item.get("sessions") != sessions or not item.get("range_start")):
                errors.append("Missing calendar session choices: " + row["url"])
            window = verified_visit_window(row)
            if window and item.get("visit_window") != window:
                errors.append("Missing calendar visit window: " + row["url"])
            if row.get("event_start") and not (item.get("date") or item.get("range_start")):
                errors.append("Dated event missing from calendar grid: " + row["url"])
            if row.get("last_open_day") and item.get("reminder_date") != row["last_open_day"]:
                errors.append("Missing last-open-day reminder: " + row["url"])
            if row.get("exhibition_close_date") and item.get("exhibition_close_date") != row["exhibition_close_date"]:
                errors.append("Missing exhibition closing: " + row["url"])
    if data.get('event_count') != len(events):
        errors.append('Calendar event count differs from its entries')
    if feed is not None:
        if feed != ical_bytes(events, data['published_at'], closings=data.get('subscription_closings', [])):
            errors.append('Subscription feed differs from the published calendar dates, UIDs, or content')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--issue', default='issues/current.json')
    parser.add_argument('--html', default='calendar.html')
    parser.add_argument('--feed')
    args = parser.parse_args()
    issue = json.loads(Path(args.issue).read_text())
    data = extract_calendar_data(Path(args.html).read_text())
    errors = validate_calendar(issue, data, Path(args.feed).read_bytes() if args.feed else None)
    if errors:
        raise SystemExit('; '.join(errors))
    print(f"Calendar {data['issue_number']}: {data['event_count']} canonical events; "
          + ('subscription bytes match; planning counts: ' + json.dumps(subscription_counts(data['events'], data.get('subscription_closings', []), publication_date=data['published_at'][:10])) if args.feed else 'published edition matches'))


if __name__ == '__main__':
    main()
