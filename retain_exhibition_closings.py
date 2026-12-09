#!/usr/bin/env python3
"""Retain verified closing dates of long-running exhibitions across issue changes.

Source of truth is the curator-reviewed issue JSON. This file never upgrades a
probe candidate to a reviewed event, nor creates timed calendar subscriptions.
"""
import argparse
import json
from datetime import date
from pathlib import Path

from build_calendar import build_data


def update_archive(issue, previous=None):
    prior = (previous or {}).get("closings", [])
    publication = date.fromisoformat(issue["published_at"][:10])
    retained = {}
    for entry in prior:
        if not isinstance(entry, dict):
            continue
        try:
            end = date.fromisoformat(entry["close_date"])
        except (KeyError, TypeError, ValueError):
            continue
        if end >= publication and entry.get("url", "").startswith("https://"):
            retained[entry["url"]] = dict(entry)

    # A current cancelled listing invalidates an older remembered closing.
    for section in ("top3", "new_discoveries", "worth_reconsidering", "calendar_only_events"):
        for entry in issue.get(section, []):
            if not isinstance(entry, dict):
                continue
            url = entry.get("url")
            review = entry.get("final_review") or {}
            if not isinstance(url, str):
                continue
            if (review.get("organizer_source_url") == url
                    and review.get("event_status") in ("cancelled", "rescheduled")):
                retained.pop(url, None)

    compiled = build_data(issue)
    reviewed = {
        row["url"]: row
        for section in ("top3", "new_discoveries", "worth_reconsidering", "calendar_only_events")
        for row in issue.get(section, [])
        if isinstance(row, dict) and isinstance(row.get("url"), str)
    }
    for event in compiled["events"]:
        window = event.get("visit_window")
        row = reviewed.get(event["url"], {})
        review = row.get("final_review") or {}
        if not window or not event.get("is_ongoing_exhibition") or not event["url"].startswith("https://"):
            continue
        if (review.get("organizer_source_url") != event["url"]
                or review.get("event_status") != "scheduled"
                or not review.get("checked_at")):
            continue
        if review.get("booking_status") in ("sold_out", "cancelled", "unavailable"):
            continue
        end = date.fromisoformat(event.get("exhibition_close_date") or window["end"])
        begin = date.fromisoformat(window["start"])
        if (end - begin).days < 14 or end < publication:
            continue
        retained[event["url"]] = {
            "title": event["title"],
            "url": event["url"],
            "venue": event.get("venue", ""),
            "description": event.get("description", ""),
            "start_date": window["start"],
            "close_date": end.isoformat(),
            "last_verified_at": review["checked_at"],
            "source_issue": issue["issue_number"],
        }
    return {"schema_version": 1, "closings": sorted(
        retained.values(), key=lambda row: (row["close_date"], row["title"])
    )}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issue", default="issues/current.json")
    parser.add_argument("--archive", default="issues/retained-exhibition-closings.json")
    args = parser.parse_args()
    issue = json.loads(Path(args.issue).read_text(encoding="utf-8"))
    archive = Path(args.archive)
    prior = json.loads(archive.read_text()) if archive.exists() else {}
    result = update_archive(issue, prior)
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Retained", len(result["closings"]), "verified exhibition closings; public calendar and subscription")


if __name__ == "__main__":
    main()
