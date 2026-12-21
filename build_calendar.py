#!/usr/bin/env python3
"""Render a public, no-send events calendar from the current editorial issue.

No subscriber, Gmail, authorization, or private records are read. No invented
dates: exact verified sessions, visit ranges and closing dates can appear in the
calendar. Unknown dates remain flexible personal reminders.
"""
import argparse
import json
import re
from datetime import date as calendar_date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from editorial_scanning import enhance, has_verified_last_chance
from calendar_ical import filename as ical_filename, PUBLIC_BASE, closing_identity, closing_key, closing_preference
from editorial_pool_audit import has_event_provenance
from copy import deepcopy

ROOT = Path(__file__).resolve().parent
TZ = ZoneInfo("Europe/Stockholm")
SECTIONS = ("top3", "new_discoveries", "worth_reconsidering", "calendar_only_events")


def timestamp(value):
    if not value:
        return None
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return t.astimezone(TZ) if t.tzinfo else None
    except (ValueError, AttributeError, TypeError):
        return None


def https_url(value):
    try:
        p = urlparse(value or "")
        return bool(p.scheme == "https" and p.netloc and not p.username and not p.password)
    except (ValueError, TypeError):
        return False


def calendar_extra_approved(entry, issue, *, root=None):
    """Only original, dated editorial evidence may populate calendar-only listings.

    The source probe/checklist is not a review. Its unverified candidate links
    must never become public events just because a website returned HTTP 200.
    """
    url = entry.get("url")
    review = entry.get("final_review") or {}
    source_id = entry.get("source_id")
    published = timestamp(issue.get("published_at"))
    checked = timestamp(review.get("checked_at"))
    if not (https_url(url) and source_id and published and checked):
        return False
    age = published - checked
    if not (timedelta(0) <= age <= timedelta(hours=72)):
        return False
    if review.get("organizer_source_url") != url or review.get("event_status") != "scheduled":
        return False
    if review.get("booking_status") in ("sold_out", "cancelled", "unavailable"):
        return False
    if not (entry.get("title") and entry.get("dates") and entry.get("venue")):
        return False
    if entry.get("event_start") and timestamp(entry["event_start"]) is None:
        return False
    return has_event_provenance(issue, entry, root=root if root is not None else ROOT)



def verified_session_end(entry, beginning):
    """Infer a single-event end ONLY from an explicit end or matching time range.

    The general event_end field may be an exhibition closing date; do not
    interpret that as a particular session's duration.
    """
    if beginning is None:
        return None
    explicit = timestamp(entry.get("session_end"))
    if explicit:
        delta = explicit - beginning
        return explicit if timedelta(0) < delta <= timedelta(hours=24) else None

    dates = entry.get("dates") or ""
    start_clock = beginning.strftime("%H:%M")
    # Only trust a displayed range whose start matches the verified event_start.
    # This also handles "doors 17:00, film 18:00–20:00" safely.
    ranges = re.finditer(r"(?<!\d)(\d{1,2}:\d{2})\s*[–—-]\s*(\d{1,2}:\d{2})(?!\d)", dates)
    candidate = None
    for match in ranges:
        try:
            left_h, left_m = map(int, match.group(1).split(":"))
            right_h, right_m = map(int, match.group(2).split(":"))
            if max(left_h, right_h) > 23 or max(left_m, right_m) > 59:
                continue
        except ValueError:
            continue
        if f"{left_h:02d}:{left_m:02d}" == start_clock:
            candidate = (right_h, right_m)
            break

    if candidate is None:
        # An explicit end-time cue is valid even for listings with doors time.
        match = re.search(r"\bends?\s+(?:at\s+)?(\d{1,2}):(\d{2})\b", dates, re.I)
        if match:
            hour, minute = int(match.group(1)), int(match.group(2))
            if hour <= 23 and minute <= 59:
                candidate = (hour, minute)

    if candidate is None:
        return None
    end = beginning.replace(hour=candidate[0], minute=candidate[1], second=0, microsecond=0)
    if end <= beginning:
        end += timedelta(days=1)
    delta = end - beginning
    return end if timedelta(0) < delta <= timedelta(hours=24) else None


# Exact date ranges support optional personal visits and transparent
# all-day subscription entries. Never infer opening hours or sessions.
_MONTHS = {name: n for n, names in enumerate((
    ("jan", "january"), ("feb", "february"), ("mar", "march"),
    ("apr", "april"), ("may",), ("jun", "june"),
    ("jul", "july"), ("aug", "august"), ("sep", "sept", "september"),
    ("oct", "october"), ("nov", "november"), ("dec", "december"),
), 1) for name in names}
_EXACT_WINDOW = re.compile(
    r"(?<!\d)(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\s*[–—-]\s*"
    r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})(?!\d)"
)


def verified_visit_window(entry):
    """Return explicit date bounds (no inferred opening hours or sessions)."""
    try:
        if entry.get("visit_start") and entry.get("visit_end"):
            first = calendar_date.fromisoformat(entry["visit_start"])
            last = calendar_date.fromisoformat(entry["visit_end"])
        else:
            note = (entry.get("schedule_note") or "") + " " + (entry.get("dates") or "")
            match = _EXACT_WINDOW.search(note)
            if not match:
                return None
            a, am, ay, b, bm, by = match.groups()
            first = calendar_date(int(ay), _MONTHS[am.lower()], int(a))
            last = calendar_date(int(by), _MONTHS[bm.lower()], int(b))
        if not (first <= last and (last - first).days <= 730):
            return None
        return {"start": first.isoformat(), "end": last.isoformat()}
    except (ValueError, KeyError, TypeError):
        return None


def is_ongoing_exhibition(entry):
    """Do not retain theatre runs or festivals as 'exhibition closing' markers."""
    category = str(entry.get("experience_type") or entry.get("category") or "").casefold()
    if category in ("exhibition", "installation", "museum exhibition", "gallery exhibition"):
        return True
    if category in ("performance", "concert", "festival", "workshop", "film", "theatre"):
        return False
    note = str(entry.get("schedule_note") or "").casefold()
    return any(cue in note for cue in (
        "exhibition", "museum hours", "gallery hours", "visiting hours"
    ))


def verified_sessions(entry):
    """Only explicitly timestamped, independently curated session choices."""
    rows = entry.get("sessions")
    if not isinstance(rows, list):
        return []
    choices, seen = [], set()
    for row in rows[:40]:
        if not isinstance(row, dict):
            continue
        start = timestamp(row.get("event_start"))
        if start is None or start.isoformat() in seen:
            continue
        seen.add(start.isoformat())
        end = verified_session_end(row, start)
        label = row.get("dates") or start.strftime("%a %d %b · %H:%M")
        choices.append({
            "label": str(label)[:140],
            "date": start.date().isoformat(),
            "time": start.strftime("%H:%M"),
            "start_utc": start.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
            "end_utc": end.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ") if end else None,
        })
    return sorted(choices, key=lambda row: row["start_utc"])[:20]


def calendar_schedule(issue):
    """Apply exact Issue 007 calendar-only transcription, never to another issue."""
    issue = deepcopy(issue)
    if (issue.get("issue_number"), issue.get("window_start"), issue.get("window_end")) != ("007", "2026-12-06", "2026-12-19"):
        return issue
    path = ROOT / "issues/calendar-schedule-007.json"
    if not path.exists():
        return issue
    rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
    for section in SECTIONS:
        for entry in issue.get(section, []):
            correction = rows.get(entry.get("url"))
            review = entry.get("final_review") or {}
            if (correction and correction["title"] == entry.get("title")
                    and correction["dates"] == entry.get("dates")
                    and correction["checked_at"] == review.get("checked_at")
                    and review.get("organizer_source_url") == entry.get("url")
                    and review.get("event_status") == "scheduled"):
                entry.update(correction["fields"])
    return issue


def build_data(issue, *, feed_file="calendar.ics", events_dir="calendar-events", archived_closings=None):
    if not issue.get("issue_number") or not issue.get("published_at"):
        raise ValueError("A published issue with a dated publication time is required")
    publication = timestamp(issue["published_at"])
    if publication is None:
        raise ValueError("published_at requires a timezone")
    canonical_issue = issue
    issue = enhance(calendar_schedule(issue))
    start = calendar_date.fromisoformat(issue['window_start']) if issue.get('window_start') else publication.date()
    end = start + timedelta(days=13)
    display_start = calendar_date.fromisoformat(issue.get("late_scope_starts") or start.isoformat())
    if not start <= display_start <= end:
        raise ValueError("Calendar display start must remain within the reviewed issue window")
    items, seen = [], set()
    for section in SECTIONS:
        for index, entry in enumerate(issue.get(section, [])):
            if section == "calendar_only_events" and not calendar_extra_approved(canonical_issue[section][index], canonical_issue):
                continue
            url = entry.get("url", "")
            if not https_url(url):
                continue
            title = entry.get("display_title") or entry.get("title", "").strip()
            if not title:
                continue
            # Do not collapse separate events pointing to a general venue calendar.
            key = (url, re.sub(r"[^a-z0-9]+", " ", title.casefold()).strip())
            if key in seen:
                continue
            seen.add(key)
            sessions = verified_sessions(entry)
            beginning = timestamp(entry.get("event_start"))
            if sessions:
                beginning = datetime.strptime(sessions[0]["start_utc"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone(TZ)
            if section == "calendar_only_events" and beginning and not (start <= beginning.date() <= end):
                continue
            closing = timestamp(entry.get("event_end"))
            verified_closing = bool(closing and has_verified_last_chance(entry, issue))
            visit_window = verified_visit_window(entry)
            session_end = verified_session_end(entry, beginning)
            if sessions and sessions[0]["end_utc"]:
                session_end = datetime.strptime(sessions[0]["end_utc"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone(TZ)
            # A multi-day exhibition/festival is not a continuous hourly
            # session. Only a distinct scheduled opening/session stays timed.
            span = (closing - beginning) if closing and beginning else timedelta(0)
            dates_text = (entry.get("dates") or "").lower()
            explicit_timed_opening = any(cue in dates_text for cue in ("opening at", "opening 18:", "opening 19:", "doors", "show", "concert"))
            if beginning and visit_window and not sessions and not session_end and (
                entry.get("calendar_mode") == "multi_day"
                or (span > timedelta(days=1) and not explicit_timed_opening
                    and any(cue in dates_text for cue in ("through", "until", "runs", "festival", "exhibition", "multi-day")))
            ):
                beginning = None
            # Last chance is pinned to the CLOSING DATE only if no precise
            # session is specified; don't imply it is a one-day performance.
            date = beginning.date().isoformat() if beginning else closing.date().isoformat() if verified_closing else None
            kind = "event" if beginning else "closing" if verified_closing else "flexible"
            # Keep actual closing dates separate from a temporary holiday break.
            review = entry.get("final_review") or {}
            reviewed = (review.get("organizer_source_url") == url and review.get("event_status") == "scheduled"
                        and review.get("booking_status") not in ("sold_out", "cancelled", "unavailable"))
            exhibition = is_ongoing_exhibition(entry)
            close_day = entry.get("exhibition_close_date") if reviewed and exhibition else None
            if close_day is None and reviewed and exhibition and visit_window:
                if entry.get("calendar_mode") != "multi_day":
                    close_day = visit_window["end"]
            last_open = entry.get("last_open_day") if reviewed else None
            reminder = last_open or (close_day if close_day and display_start.isoformat() <= close_day <= end.isoformat() else None)
            range_start = range_end = None
            if len(sessions) > 1:
                range_start, range_end = sessions[0]["date"], sessions[-1]["date"]
            elif kind == "flexible" and visit_window:
                range_start = max(visit_window["start"], display_start.isoformat())
                range_end = min(visit_window["end"], end.isoformat())
                if range_start > range_end:
                    range_start = range_end = None
            event = {
                "id": f"{section}-{index}",
                "title": title,
                "section": section,
                "venue": entry.get("venue", ""),
                "dates": entry.get("dates", ""),
                "description": entry.get("description", ""),
                "price": entry.get("price", ""),
                "booking": entry.get("booking", ""),
                "schedule_note": entry.get("schedule_note", ""),
                "url": url,
                "date": date,
                "time": beginning.strftime("%H:%M") if beginning else None,
                "single_event_end": session_end.isoformat() if session_end else None,
                "visit_window": visit_window,
                "is_ongoing_exhibition": exhibition,
                "range_start": range_start,
                "range_end": range_end,
                "exhibition_close_date": close_day,
                "reminder_date": reminder,
                "last_open_day": last_open,
                "sessions": sessions if len(sessions) > 1 else [],
                "closing_date": closing.date().isoformat() if verified_closing else close_day,
                "last_chance": verified_closing or bool(reminder),
                "kind": kind,
            }
            event["ical_url"] = "./" + events_dir + "/" + ical_filename(event) if date and kind in ("event", "closing") else None
            items.append(event)
    items.sort(key=lambda x: (x["date"] is None, x["date"] or "", x["time"] or "99:99", x["title"].casefold()))
    # Separate long-term closing records from the current edition's experience count.
    later_closings, closing_keys = [], set()
    subscription_closings = []
    current_endings = {closing_identity(e["url"], e["exhibition_close_date"]): e["exhibition_close_date"] for e in items if e.get("exhibition_close_date")}
    invalidated = {closing_identity(row["url"], row.get("exhibition_close_date")) for section in SECTIONS for row in issue.get(section, [])
                   if row.get("url") and (row.get("final_review") or {}).get("organizer_source_url") == row["url"]
                   and (row.get("final_review") or {}).get("event_status") in ("cancelled", "rescheduled")}
    for event in items:
        window = event.get("visit_window")
        closing_day = event.get("exhibition_close_date") or (window.get("end") if window and event.get("is_ongoing_exhibition") and not event.get("last_open_day") else None)
        if closing_day and closing_day > end.isoformat() and closing_day >= publication.date().isoformat():
            key = closing_key(event["url"], closing_day)
            if key in closing_keys:
                continue
            closing_keys.add(key)
            later_closings.append({
                "id": "future-" + event["id"],
                "origin_event_id": event["id"],
                "title": event["title"], "url": event["url"],
                "venue": event["venue"], "date": closing_day,
                "archive": False,
            })
    archive_keys = set()
    for entry in sorted((e for e in (archived_closings or []) if isinstance(e, dict) and isinstance(e.get("url"), str)), key=closing_preference):
        if not isinstance(entry, dict):
            continue
        url, closing_day = entry.get("url"), entry.get("close_date")
        if not (https_url(url) and isinstance(closing_day, str)):
            continue
        try:
            calendar_date.fromisoformat(closing_day)
        except ValueError:
            continue
        key = closing_key(url, closing_day)
        last_reviewed = timestamp(entry.get("last_verified_at"))
        if not last_reviewed:
            continue
        identity = closing_identity(url, closing_day)
        if (closing_day < publication.date().isoformat() or identity in invalidated
                or current_endings.get(identity, closing_day) != closing_day or key in archive_keys):
            continue
        archive_keys.add(key)
        subscription_closings.append({
                "title": entry.get("title") or "Exhibition", "url": url,
                "venue": entry.get("venue", ""), "close_date": closing_day,
                "description": entry.get("description", ""),
                "last_verified": last_reviewed.date().isoformat(),
        })
        if closing_day <= end.isoformat() or key in closing_keys:
            continue
        closing_keys.add(key)
        later_closings.append({
            "id": "retained-" + str(len(later_closings)),
            "origin_event_id": None,
            "title": entry.get("title") or "Exhibition",
            "url": url,
            "venue": entry.get("venue", ""),
            "date": closing_day,
            "last_verified": last_reviewed.date().isoformat(),
            "archive": True,
        })
    later_closings.sort(key=lambda x: (x["date"], x["title"].casefold()))
    return {
        "issue_number": issue["issue_number"],
        "date_range": issue.get("date_range", ""),
        "published_at": issue["published_at"],
        "window_start": start.isoformat(),
        "display_start": display_start.isoformat(),
        "window_end": end.isoformat(),
        "timezone": "Europe/Stockholm",
        "subscribe_url": PUBLIC_BASE + feed_file,
        "webcal_url": "webcal://" + PUBLIC_BASE.removeprefix("https://") + feed_file,
        "download_feed_url": "./" + feed_file,
        "event_count": len(items),
        "events": items,
        "future_closings": later_closings,
        "subscription_closings": sorted(subscription_closings, key=lambda x: (x["close_date"], x["url"])),
    }


def render(source, output, *, feed_file="calendar.ics", events_dir="calendar-events", archive_file=None):
    from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
    archive = json.loads(Path(archive_file).read_text(encoding="utf-8")) if archive_file and Path(archive_file).exists() else {}
    data = build_data(json.loads(Path(source).read_text(encoding="utf-8")),
                      feed_file=feed_file, events_dir=events_dir,
                      archived_closings=archive.get("closings", []))
    # Protect inline JSON from breaking out of <script type=application/json>.
    # Safe text is created by calendar.js using textContent, never innerHTML.
    blob = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    for original, replacement in (("<", r"\u003c"), (">", r"\u003e"), ("&", r"\u0026")):
        blob = blob.replace(original, replacement)
    env = Environment(loader=FileSystemLoader(ROOT), undefined=StrictUndefined,
                      autoescape=select_autoescape(default=True))
    rendered = env.get_template("calendar_template.html.j2").render(
        data=data, json_blob=blob
    )
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rendered, encoding="utf-8")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="issues/current.json")
    parser.add_argument("--output", default="calendar.html")
    parser.add_argument("--feed-file", default="calendar.ics")
    parser.add_argument("--events-dir", default="calendar-events")
    parser.add_argument("--archive-file", help="Optional public reviewed-exhibition closing archive")
    args = parser.parse_args()
    result = render(args.data, args.output, feed_file=args.feed_file,
                    events_dir=args.events_dir, archive_file=args.archive_file)
    pinned = sum(x["date"] is not None for x in result["events"])
    print(f"Calendar #{result['issue_number']}: {pinned} dated, "
          f"{result['event_count']-pinned} flexible; no sending")
