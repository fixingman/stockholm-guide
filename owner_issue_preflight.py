#!/usr/bin/env python3
"""Rehearse owner-only next-issue release gates, without email sending.

A complete preflight only authorizes the later production validator, *not* Gmail.
Never treat a green GitHub smoke check as authority to send BCC recipients.
"""
import argparse
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from source_coverage import audit as coverage_audit, timestamp
from editorial_pool_audit import audit as pool_audit

REQUIRED_IMAGE_REVIEW = ("event_match", "source_page", "reviewer", "checked_at")


def assess(issue, registry, *, previously_sent=None, owner_history=(), now=None):
    now = now or datetime.now(timezone.utc)
    coverage = coverage_audit(issue, registry, strict=True, as_of=now)
    # Research drafts intentionally have no publication timestamp. Keep the
    # actual strict audit fail-closed, but report a separate planning count
    # rather than telling the editor to redo valid reviews.
    missing_clock = timestamp(issue.get("published_at")) is None
    planning = (coverage_audit(dict(issue, published_at=now.isoformat()), registry,
                              strict=True, as_of=now) if missing_clock else coverage)
    pool = pool_audit(issue)
    target = str(issue.get("issue_number", ""))
    errors = []
    try:
        prior_number = int((previously_sent or {}).get("issue_number", "005"))
        prior_owner = [int(r["issue_number"]) for r in owner_history
                       if r.get("delivery_verified") is True
                       and r.get("source_commit_sha") and r.get("html_sha256")
                       and r.get("window_start", "") < issue.get("window_start", "")]
        expected = max([prior_number] + prior_owner) + 1
        if int(target) != expected or expected < 6:
            errors.append(f"Expected Issue {expected:03}, not another publication or a previous issue")
    except (ValueError, TypeError):
        errors.append("Invalid next issue number")
    if issue.get("draft_status") not in (None, "editorially_complete"):
        errors.append("Draft is still marked incomplete: " + str(issue.get("draft_status")))
    try:
        start = date.fromisoformat(issue["window_start"])
        end = date.fromisoformat(issue["window_end"])
        prior_date = date.fromisoformat((previously_sent or {}).get("window_start")
                                        or (previously_sent or {})["published_at"][:10])
        if start.weekday() != 6 or end != start + timedelta(days=13) or start <= prior_date:
            errors.append("Expected a new Sunday-starting 14-day editorial window")
    except (KeyError, TypeError, ValueError):
        errors.append("Missing valid editorial window or prior issue date")
    featured = issue.get("top3") or []
    if len(featured) != 3:
        errors.append(f"Expected exactly three new featured events; found {len(featured)}")
    previously = {
        row.get("url") for row in (previously_sent or {}).get("top3", [])
    }
    for event in featured:
        if event.get("url") in previously:
            errors.append("A featured event repeats the prior newsletter: " + str(event.get("title")))
        photos = event.get("image_identity_review") or {}
        if not all(photos.get(field) for field in REQUIRED_IMAGE_REVIEW):
            errors.append("Missing image identity-review evidence: " + str(event.get("title")))
    if missing_clock:
        errors.append("Missing timezone-aware candidate published_at; "
                      f"{planning['reviewed_count']}/{planning['registered_count']} genuine reviews pass the planning audit. "
                      "Set the intended candidate publication timestamp at finalization; strict release remains blocked.")
    if not planning["ready_for_source_coverage"]:
        errors.append(f"Source coverage incomplete: {planning['reviewed_count']}/{planning['registered_count']} genuine full-window reviews; minimum {planning['minimum_reviewed_count']}")
    if not pool["ok"]:
        errors.append("Verified eligible-event pool does not reconcile to email/calendar")
    return {
        "issue_number": target,
        "date_range": issue.get("date_range"),
        "source_count": coverage["registered_count"],
        "reviewed_source_count": planning["reviewed_count"],
        "strict_reviewed_source_count": coverage["reviewed_count"],
        "source_count_basis": "planning_only_missing_published_at" if missing_clock else "strict",
        "publication_timestamp_required": missing_clock,
        "blocked_source_count": coverage["blocked_count"],
        "missing_source_count": coverage["not_checked_count"],
        "eligible_verified_event_count": pool["eligible_verified"],
        "newsletter_event_count": pool["newsletter"],
        "calendar_only_count": pool["calendar_only"],
        "coverage": coverage,
        "planning_coverage": planning if missing_clock else None,
        "event_pool": pool,
        "preflight_ready_for_strict_release_validation": not errors,
        "owner_email_allowed": False,
        "subscriber_email_allowed": False,
        "errors": errors,
        "note": (
            "Passing these offline gates is NOT enough to send any email. A later "
            "full delivery_guard, real 3-photo visual QA, source SHA/HTML digest "
            "validation and private Gmail owner-only receipt are required."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issue", default="issues/next-draft.json")
    parser.add_argument("--registry", default="discovery_sources.json")
    parser.add_argument("--previous", default="issues/current.json")
    parser.add_argument("--owner-history", default="issues/owner-rehearsal-history.json")
    parser.add_argument("--output", default="release/owner-issue-preflight.json")
    args = parser.parse_args()
    load = lambda path: json.loads(Path(path).read_text(encoding="utf-8"))
    history_path = Path(args.owner_history)
    history = load(history_path).get("records", []) if history_path.exists() else []
    report = assess(load(args.issue), load(args.registry), previously_sent=load(args.previous), owner_history=history)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({
        "ready": report["preflight_ready_for_strict_release_validation"],
        "reviewed_sources": report["reviewed_source_count"],
        "total_sources": report["source_count"],
        "verified_events": report["eligible_verified_event_count"],
        "errors": report["errors"],
        "report": str(output),
        "gmail_send": "NEVER_PERMITTED_BY_THIS_WORKFLOW",
    }, indent=2))
    return 0 if report["preflight_ready_for_strict_release_validation"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
