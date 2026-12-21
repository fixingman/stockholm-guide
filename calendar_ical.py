#!/usr/bin/env python3
"""Publish standards-compliant, read-only iCalendar feeds from verified calendar data.

The subscription is for planning: free 15-minute start markers and persistent one-day closing reminders.
The website and individual downloads retain flexible visit choices.
"""
import argparse
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
import re

STOCKHOLM = ZoneInfo("Europe/Stockholm")
PUBLIC_BASE = "https://fixingman.github.io/stockholm-guide/"
SUBSCRIPTION_TIMED_SECTIONS = frozenset(("top3", "new_discoveries"))


def closing_identity(url, day=None):
    """Known organizer exhibition aliases only, never generic URL/title merging."""
    p = urlsplit(url)
    path = p.path.rstrip("/")
    # Do not strip query parameters (some identify distinct events).
    if p.scheme != "https" or p.query or p.fragment:
        return url
    if p.netloc == "stockholm.fotografiska.com":
        match = re.fullmatch(r"/(?:en|sv)/exhibitions/([^/]+)", path)
        if match:
            return "fotografiska:exhibition:" + match[1]
    if p.netloc == "bonnierskonsthall.se":
        match = re.fullmatch(r"/(?:en/)?utstallning/([^/]+)", path)
        if match:
            slug = match[1]
            if slug == "maria-bonnier-dahlins-stiftelses-stipendiater-2026-01":
                slug = "maria-bonnier-dahlin-foundation-grant-recipients-2026-01"
            return "bonniers:exhibition:" + slug
    # The competition FAQ is reused annually: match this verified edition only.
    if day == "2027-01-10" and (
        (p.netloc == "pepparkakshus.arkdes.se" and path == "/en/questions-and-answers")
        or (p.netloc == "arkdes.se" and path == "/en/exhibitions/gingerbread-house-2026")
    ):
        return "arkdes:gingerbread-house-2026"
    return url


def closing_preference(event):
    """Keep the existing English organizer-page UID where known aliases coexist."""
    url = event["url"]
    p = urlsplit(url)
    return (p.netloc == "pepparkakshus.arkdes.se", not p.path.startswith("/en/"), url)


def closing_key(url, day):
    return closing_identity(url, day), day


def filename(event):
    """Stable across newsletter sections and repeated publications."""
    identity = "\n".join((event["url"], event["title"], event["date"] or "", event["kind"]))
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24] + ".ics"


def ical_text(value):
    """RFC 5545 TEXT escaping (including line breaks)."""
    value = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    return value.replace("\\", "\\\\").replace(";", r"\;").replace(",", r"\,").replace("\n", r"\n")


def folded(line):
    """Fold at <= 75 UTF-8 octets, never splitting a Unicode character."""
    chunks, chunk = [], ""
    for char in line:
        candidate = chunk + char
        if len(candidate.encode("utf-8")) > 75:
            chunks.append(chunk)
            chunk = " " + char
        else:
            chunk = candidate
    chunks.append(chunk)
    return "\r\n".join(chunks)


def event_lines(event, stamp, *, single_download=False):
    if not event.get("date") or event.get("kind") not in ("event", "closing"):
        return []
    day = date.fromisoformat(event["date"])
    summary = ("Closing reminder: " if event["kind"] == "closing" and not event.get("last_open_day") else "") + event["title"]
    notes = [event.get("description", ""), event.get("dates", "")]
    if event.get("price"):
        notes.append("Price: " + event["price"])
    if event.get("booking"):
        notes.append("Booking: " + event["booking"])
    if event["kind"] == "closing":
        if event.get("last_verified"):
            notes.append("Closing date last verified: " + event["last_verified"])
        notes.append("Last open day before a temporary break; not the final exhibition date." if event.get("last_open_day") else "Closing-day reminder only; no opening time is implied.")
    else:
        if not event.get("single_event_end"):
            notes.append("End time is not confirmed; check the organizer.")
    if event["kind"] == "event" and not single_download:
        start = datetime.combine(day, datetime.strptime(event["time"], "%H:%M").time(), tzinfo=STOCKHOLM)
        schedule = "Actual start: " + start.strftime("%H:%M")
        if event.get("single_event_end"):
            end = datetime.fromisoformat(event["single_event_end"])
            if end.tzinfo is None or end <= start:
                raise ValueError("Single-event end must be an offset-aware time after start")
            end = end.astimezone(STOCKHOLM)
            schedule += " · Actual end: " + (end.strftime("%H:%M") if end.date() == day else end.strftime("%d %b %H:%M"))
            minutes = int((end.astimezone(timezone.utc) - start.astimezone(timezone.utc)).total_seconds() // 60)
            schedule += f" · Duration: {minutes // 60}h {minutes % 60:02d}m"
        notes += [schedule + " (Stockholm time).", "15-minute discovery marker only; not the event duration. Add individually for the actual interval."]
        if event.get("subscription_alternative_sessions"):
            notes.append("First upcoming verified session shown. Other session choices: " + PUBLIC_BASE + "calendar.html")
    notes.append("Official event page: " + event["url"])
    content = [
        "BEGIN:VEVENT",
        "UID:" + event.get("subscription_uid", filename(event)[:-4]) + "@fixingman.github.io",
        "DTSTAMP:" + stamp,
        "SUMMARY:" + ical_text(summary),
        "DESCRIPTION:" + ical_text("\n".join(x for x in notes if x)),
    ]
    if event["kind"] == "closing":
        last_day = day
        content += [
            "DTSTART;VALUE=DATE:" + day.strftime("%Y%m%d"),
            "DTEND;VALUE=DATE:" + (last_day + timedelta(days=1)).strftime("%Y%m%d"),
            "TRANSP:TRANSPARENT",
        ]
    else:
        if not event.get("time"):
            raise ValueError("A timed session needs an actual time")
        hour, minute = map(int, event["time"].split(":"))
        start = datetime(day.year, day.month, day.day, hour, minute, tzinfo=STOCKHOLM)
        content.append("DTSTART:" + start.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
        if not single_download:
            # Marker duration is deliberate presentation, not an inferred actual end.
            content.extend(["DTEND:" + (start.astimezone(timezone.utc) + timedelta(minutes=15)).strftime("%Y%m%dT%H%M%SZ"), "TRANSP:TRANSPARENT"])
        # Individual downloads retain confirmed intervals only.
        elif event.get("single_event_end"):
            end = datetime.fromisoformat(event["single_event_end"])
            if end.tzinfo is None or end <= start:
                raise ValueError("Single-event end must be an offset-aware time after start")
            content.append("DTEND:" + end.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    content.append("LOCATION:" + ical_text(event.get("venue", "")))
    # URLs are URI values, not iCalendar TEXT. Reject embedded control chars.
    url = event["url"]
    if any(c in url for c in ("\r", "\n", "\x00")):
        raise ValueError("Invalid event URL control character")
    content.extend(["URL:" + url, "END:VEVENT"])
    return content


def subscription_events(events, closings=(), *, publication_date=None):
    """Curated timed picks plus all verified closing dates; no all-day ranges."""
    result = []
    seen = set()
    closing_keys = set()
    # Keep a canonical existing archive UID when a later edition uses the
    # alternate language URL. Do not change the UID scheme for unrelated events.
    preferred_archives = {}
    for archived in sorted(closings, key=closing_preference):
        if archived.get("close_date"):
            preferred_archives.setdefault(closing_key(archived["url"], archived["close_date"]), archived)
    # Actual final dates take precedence over a stale archived date.
    current_endings = {closing_identity(e["url"], e["exhibition_close_date"]): e["exhibition_close_date"] for e in events if e.get("exhibition_close_date")}

    def add_closing(event, day, *, before_break=False):
        if not day or (publication_date and day < publication_date):
            return
        key = closing_key(event["url"], day)
        if key in closing_keys:
            return
        reminder = dict(event, date=day, kind="closing", single_event_end=None,
                        reminder_date=None, last_open_day=day if before_break else None)
        anchor = preferred_archives.get(key)
        uid_row = reminder
        if (anchor and anchor["url"] != event["url"]
                and closing_preference(anchor) < closing_preference(event) and not before_break):
            uid_row = dict(reminder, url=anchor["url"], title=anchor["title"])
        uid = filename(uid_row)[:-4]
        if uid in seen:
            return
        closing_keys.add(key)
        seen.add(uid)
        if before_break:
            reminder["title"] = "Last open day before break: " + event["title"]
        reminder["subscription_uid"] = uid
        result.append(reminder)

    for event in events:
        sessions = event.get("sessions") or []
        timed_pick = event.get("section") in SUBSCRIPTION_TIMED_SECTIONS and event.get("kind") == "event"
        if sessions and timed_pick:
            # One deterministic planning suggestion, not a claim that one
            # performance is better: choose the first verified upcoming session.
            eligible = [s for s in sessions if not publication_date or
                        datetime.strptime(s["start_utc"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone(STOCKHOLM).date().isoformat() >= publication_date]
            for session in sorted(eligible, key=lambda s: s["start_utc"])[:1]:
                start = datetime.strptime(session["start_utc"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
                end = session.get("end_utc")
                end = datetime.strptime(end, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).isoformat() if end else None
                local = start.astimezone(STOCKHOLM)
                uid = hashlib.sha256((event["url"] + "\n" + event["title"] + "\n" + session["start_utc"]).encode()).hexdigest()[:24]
                if uid in seen:
                    continue
                seen.add(uid)
                result.append(dict(event, date=local.date().isoformat(), time=local.strftime("%H:%M"),
                                   single_event_end=end, subscription_uid=uid,
                                   subscription_alternative_sessions=len(sessions) > 1))
        elif not sessions and timed_pick and event.get("date") and event.get("time") and (not publication_date or event["date"] >= publication_date):
            uid = filename(event)[:-4]
            if uid not in seen:
                seen.add(uid)
                result.append(event)
        # Actual closing dates are independent of the current issue window.
        actual = event.get("exhibition_close_date")
        add_closing(event, actual)
        reminder_day = event.get("reminder_date") or (event.get("date") if event.get("kind") == "closing" else None)
        add_closing(event, reminder_day, before_break=bool(event.get("last_open_day")))
    for closing in sorted(closings, key=closing_preference):
        day = closing.get("close_date")
        if not day or current_endings.get(closing_identity(closing["url"], day), day) != day:
            continue
        add_closing(closing, day)
    return result


def subscription_counts(events, closings=(), *, publication_date=None):
    rows = subscription_events(events, closings, publication_date=publication_date)
    return {"timed_sessions": sum(e["kind"] == "event" for e in rows),
            "all_day_reminders": sum(e["kind"] == "closing" for e in rows),
            "website_only_timed_experiences": sum(e["kind"] == "event" and e.get("section") not in SUBSCRIPTION_TIMED_SECTIONS for e in events),
            "website_only_flexible": sum(e["kind"] == "flexible" and not (e.get("reminder_date") or e.get("exhibition_close_date")) for e in events)}


def ical_bytes(events, published_at, *, single_download=False, closings=()):
    publication = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
    if publication.tzinfo is None:
        raise ValueError("Publication requires an offset")
    stamp = publication.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0",
        "PRODID:-//The Stockholm Guide//Events Calendar//EN",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "X-WR-CALNAME:" + ical_text("The Stockholm Guide"),
        "X-WR-TIMEZONE:Europe/Stockholm",
        "REFRESH-INTERVAL;VALUE=DURATION:PT12H",
        "X-PUBLISHED-TTL:PT12H",
    ]
    for event in (events if single_download else subscription_events(events, closings, publication_date=publication.astimezone(STOCKHOLM).date().isoformat())):
        lines.extend(event_lines(event, stamp, single_download=single_download))
    lines.append("END:VCALENDAR")
    return ("\r\n".join(folded(line) for line in lines) + "\r\n").encode("utf-8")


def write_feeds(data, feed_path, events_dir):
    """Generate the single subscription feed plus the individual .ics files."""
    events = [e for e in data["events"] if e.get("date") and e.get("kind") in ("event", "closing")]
    target = Path(feed_path)
    directory = Path(events_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    directory.mkdir(parents=True, exist_ok=True)
    for stale in directory.glob("*.ics"):
        stale.unlink()
    target.write_bytes(ical_bytes(data["events"], data["published_at"], closings=data.get("subscription_closings", [])))
    for event in events:
        (directory / filename(event)).write_bytes(ical_bytes([event], data["published_at"], single_download=True))
    if len({filename(e) for e in events}) != len(events):
        raise ValueError("Calendar events have colliding stable file identities")
    return len(events)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="issues/current.json")
    parser.add_argument("--output", default="calendar.ics")
    parser.add_argument("--events-dir", default="calendar-events")
    parser.add_argument("--archive-file", help="Verified retained exhibition closings, same snapshot as the rendered calendar")
    args = parser.parse_args()
    # Exactly the same approved data source and eligibility rules as the webpage.
    from build_calendar import build_data
    archive = json.loads(Path(args.archive_file).read_text(encoding="utf-8")) if args.archive_file else {}
    guide = build_data(json.loads(Path(args.data).read_text(encoding="utf-8")), archived_closings=archive.get("closings", []))
    count = write_feeds(guide, args.output, args.events_dir)
    print(f"Public read-only iCalendar: {count} individual downloads; subscription counts: {json.dumps(subscription_counts(guide['events'], guide['subscription_closings'], publication_date=guide['published_at'][:10]))}; no subscribers or email")
