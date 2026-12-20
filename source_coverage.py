#!/usr/bin/env python3
"""Verify the minimum genuine full-window source coverage for a new issue.

Reachability of a homepage (including source_sweep.py's HTTP probe) is not an
editorial scan. From Issue 006 onward publication requires 18 genuinely reviewed
sources; target the entire live registry (currently 49). Report every gap honestly.
All public data; no subscribers. Older already-sent issues are grandfathered.
"""
import argparse
import json
import re
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urlparse


MINIMUM_REVIEWED_SOURCES = 18
SOURCE_FRESHNESS_HOURS = 72


def preparation_open(issue):
    """Stable issue-specific boundary; mirror the Sunday lifecycle clock."""
    try:
        start = date.fromisoformat(issue['window_start'])
        return datetime.combine(start, time(9), ZoneInfo('Europe/Stockholm')).astimezone(timezone.utc) - timedelta(hours=72)
    except (KeyError, TypeError, ValueError):
        return None


def latest_source_check(row, primary, checked_at, now, published):
    """Optional focused unchanged-listing recheck; never replaces original review."""
    note = row.get('freshness_recheck')
    if note is None:
        return checked_at, False
    if not isinstance(note, dict):
        return checked_at, True
    at = timestamp(note.get('checked_at'))
    urls = note.get('checked_urls')
    finding = note.get('finding')
    if (not at or at < checked_at or at > min(now, published) + timedelta(minutes=10)
            or note.get('outcome') != 'unchanged'
            or not isinstance(urls, list) or primary not in urls or not all(https(u) for u in urls)
            or not isinstance(finding, str) or len(finding.strip()) < 20):
        return checked_at, True
    return at, False

REVIEWED = {"reviewed_leads", "reviewed_no_fit"}
BLOCKED = "blocked_after_retry"
ALLOWED = REVIEWED | {BLOCKED}


def timestamp(value):
    try:
        x = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return x if x.utcoffset() is not None else None
    except (ValueError, AttributeError, TypeError):
        return None


def https(url):
    if not isinstance(url, str):
        return False
    try:
        parsed = urlparse(url)
        return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username
    except ValueError:
        return False


def issue_index(issue):
    match = re.search(r"\d+", str(issue.get("issue_number", "")))
    return int(match.group()) if match else None


def research_tier(source, issue):
    """Policy is prospective from Issue 007; preserve earlier edition audits."""
    if (issue_index(issue) or 0) < 7:
        return "core"
    return source.get("research_tier", "core")


def active_source(source, issue):
    tier = research_tier(source, issue)
    if tier == "retired":
        return False
    if tier != "seasonal":
        return True
    try:
        start, end = (date.fromisoformat(issue[k]) for k in ("window_start", "window_end"))
        if end < start or (end - start).days > 366:
            return True  # Invalid scope must not silently exclude a source.
    except (KeyError, ValueError, TypeError):
        return True
    months = source.get("active_months") or []
    return not months or any((start + timedelta(days=i)).month in months
                             for i in range((end - start).days + 1))


def audit(issue, registry, *, strict=True, as_of=None, minimum_reviews=None):
    now = as_of or datetime.now(timezone.utc)
    required = MINIMUM_REVIEWED_SOURCES if minimum_reviews is None else minimum_reviews
    all_sources = registry.get("sources", [])
    known_ids = {s["id"] for s in all_sources}
    ids = {s["id"] for s in all_sources if active_source(s, issue)}
    excluded_ids = known_ids - ids
    records = (issue.get("research_coverage") or {}).get("source_scans") or []
    errors, warnings, seen = [], [], set()
    if issue_index(issue) is None:
        errors.append("Invalid issue number")
    grandfathered = issue_index(issue) is not None and issue_index(issue) <= 5
    if not strict or grandfathered:
        return {
            "ready_for_source_coverage": True,
            "policy": "historical-exemption" if grandfathered else "informational",
            "registered_count": len(ids),
            "accounted_for_count": len(records),
            "reviewed_count": 0,
            "blocked_count": 0,
            "not_checked_count": max(0, len(ids)-len(records)),
            "errors": [], "warnings": ["Full-registry audit enforced from Issue 006, no retroactive changes to previously sent issues."],
        }

    if not ids or len(known_ids) != len(all_sources):
        errors.append("Invalid or duplicated source registry IDs")
    if not isinstance(records, list):
        records = []
        errors.append("source_scans is not a list")
    published = timestamp(issue.get("published_at"))
    if not published:
        errors.append("Missing timezone-aware issue published_at")

    index = {s["id"]: s for s in registry.get("sources", [])}
    reviewed = blocked = 0
    substantive_findings = []
    reviewed_ids, incomplete_ids, incomplete_details = [], [], {}
    fresh_ids, stale_ids = [], []
    persistent_coverage = (issue_index(issue) or 0) >= 9
    opens = preparation_open(issue) if persistent_coverage else None
    for row in records:
        if not isinstance(row, dict):
            errors.append("Invalid source scan record")
            continue
        source_id = row.get("source_id")
        if not isinstance(source_id, str) or source_id not in index:
            errors.append(f"Unknown source ID: {source_id!r}")
            continue
        if source_id in seen:
            errors.append("Duplicate source ID: " + source_id)
            continue
        seen.add(source_id)
        if source_id in excluded_ids:
            continue  # Retain historical evidence; do not count inactive rows.
        row_error_start = len(errors)
        status = row.get("status")
        if status not in ALLOWED:
            errors.append(f"{source_id}: invalid, unchecked or probe-only status {status!r}")
            incomplete_ids.append(source_id)
            incomplete_details[source_id] = errors[row_error_start:]
            warnings.extend(errors[row_error_start:])
            del errors[row_error_start:]
            continue

        checked_at = timestamp(row.get("checked_at"))
        if checked_at is None or not published:
            errors.append(source_id + ": missing timestamped review")
        else:
            # Saturday scouting and Sunday final review are within the
            # 14-day issue's closing preparation window.
            age = published - checked_at
            if persistent_coverage and status in REVIEWED:
                # A genuine review of this exact edition remains coverage throughout
                # the edition; the moving age threshold is reported separately.
                if opens is None or checked_at < opens:
                    errors.append(source_id + ": source review predates this issue's preparation window")
                if age < -timedelta(minutes=10):
                    errors.append(source_id + ": source review is future-dated relative to publication")
            elif age < -timedelta(minutes=10) or age > timedelta(hours=SOURCE_FRESHNESS_HOURS):
                errors.append(source_id + ": source review is future-dated or >72h stale")
            if checked_at > now + timedelta(minutes=10):
                errors.append(source_id + ": review timestamp is in the future")

        checked_urls = row.get("checked_urls")
        if not isinstance(checked_urls, list) or not checked_urls or not all(https(url) for url in checked_urls):
            errors.append(source_id + ": missing public HTTPS checked URLs")
            checked_urls = []
        primary = index[source_id]["official_calendar_url"]
        if primary not in checked_urls:
            errors.append(source_id + ": official source calendar not checked")
        for extra in index[source_id].get("additional_discovery_urls", []):
            if extra not in checked_urls:
                category = "Luma category" if source_id == "luma-stockholm" else "source page"
                errors.append(source_id + ": mandatory " + category + " not attempted: " + extra)

        finding = row.get("finding", "")
        if not isinstance(finding, str) or len(finding.strip()) < 18:
            errors.append(source_id + ": missing specific editorial finding/obstacle")
        if status in REVIEWED:
            scope = row.get("window_review")
            if not isinstance(scope, dict):
                errors.append(source_id + ": missing full-window review evidence")
            else:
                start, end = issue.get("window_start"), issue.get("window_end")
                if not start or not end or scope.get("window_start") != start or scope.get("window_end") != end:
                    errors.append(source_id + ": review scope does not match the issue date window")
                if scope.get("pagination_status") not in ("not_applicable", "window_exhausted"):
                    errors.append(source_id + ": relevant calendar pagination not completed")
                pages = scope.get("listing_pages")
                if not isinstance(pages, list) or not pages or any(p not in checked_urls for p in pages):
                    errors.append(source_id + ": missing examined listing-page URLs")
                if scope.get("unresolved_relevant_leads") != []:
                    errors.append(source_id + ": unresolved relevant leads remain")
                reason = scope.get("completion_evidence")
                if not isinstance(reason, str) or len(reason.strip()) < 20:
                    errors.append(source_id + ": no specific evidence for full-window completion")
            if isinstance(finding, str):
                substantive_findings.append(re.sub(r"\s+", " ", finding.casefold()).strip())
            reviewer = row.get("reviewer")
            if not isinstance(reviewer, str) or len(reviewer.strip()) < 3:
                errors.append(source_id + ": no named assistant/editor who actually reviewed listing")
            if row.get("review_method") not in ("public_original_pages", "public_browser", "public_organizer_calendar"):
                errors.append(source_id + ": index HTTP probe cannot stand in for editorial review")
            if status == "reviewed_leads":
                urls = row.get("candidate_urls")
                if not isinstance(urls, list) or not urls or not all(https(url) for url in urls):
                    errors.append(source_id + ": reviewed_leads must have real public HTTPS candidate URLs")
            if len(errors) == row_error_start:
                reviewed += 1
                reviewed_ids.append(source_id)
                latest, invalid_recheck = latest_source_check(row, primary, checked_at, now, published) if persistent_coverage else (checked_at, False)
                if invalid_recheck:
                    warnings.append(source_id + ": invalid focused freshness recheck; original observation retained")
                (stale_ids if now - latest > timedelta(hours=SOURCE_FRESHNESS_HOURS) else fresh_ids).append(source_id)
            else:
                incomplete_ids.append(source_id)
                incomplete_details[source_id] = errors[row_error_start:]
                warnings.extend(errors[row_error_start:])
                del errors[row_error_start:]
        else:
            blocked += 1
            attempts = row.get("attempts")
            if not isinstance(attempts, list) or len(attempts) < 2:
                errors.append(source_id + ": blocked must show at least two documented attempts")
            elif any(not isinstance(a, dict) or not https(a.get("url")) or not str(a.get("outcome","")).strip() for a in attempts):
                errors.append(source_id + ": blocked attempts need public URL and exact outcome")
            if not isinstance(row.get("alternate_search"), str) or len(row["alternate_search"].strip()) < 12:
                errors.append(source_id + ": blocked source needs a documented alternative search")
    # Repeated boilerplate across many registrants is not a credible
    # individual editorial review. Each source requires a specific finding.
    repeated_notes = [note for note, count in Counter(substantive_findings).items()
                      if note and count >= 3]
    if repeated_notes:
        errors.append("Boilerplate identical findings reused for 3+ distinct sources; review each calendar individually")
    missing = ids - seen
    if missing:
        warnings.append("Sources never examined: " + ", ".join(sorted(missing)))
    # Allow real temporarily inaccessible public services, but not mass
    # silent crawler failure. Over 20% blocked is an incomplete release.
    max_blocked = max(2, len(ids)//5)
    if blocked > max_blocked:
        errors.append(f"Too many inaccessible sources ({blocked}/{len(ids)}); maximum {max_blocked} with evidence")
    if blocked:
        warnings.append(f"{blocked} sources inaccessible after retries; not counted as editorial reviews")
    active_accounted = len(seen & ids)
    if excluded_ids:
        warnings.append("Policy-excluded from this edition's active target: " + ", ".join(sorted(excluded_ids)))
    if active_accounted != len(ids):
        warnings.append(f"Source coverage {active_accounted}/{len(ids)} active records; target every active source")
    if persistent_coverage and stale_ids:
        warnings.append("Completed reviews older than 72h; targeted change checks, not repeat full reviews: " + ", ".join(sorted(stale_ids)))
    if reviewed < required:
        errors.append(f"Full-window reviewed sources {reviewed}/{len(ids)}; require minimum {required}")
    return {
        "ready_for_source_coverage": not errors,
        "policy": "minimum-full-window-reviews",
        "minimum_reviewed_count": required,
        "target_reviewed_count": len(ids),
        "reviewed_ids": sorted(reviewed_ids),
        "fresh_reviewed_count": len(fresh_ids),
        "freshness_recheck_ids": sorted(stale_ids),
        "source_freshness_hours": SOURCE_FRESHNESS_HOURS,
        "incomplete_count": len(incomplete_ids),
        "incomplete_ids": sorted(incomplete_ids),
        "incomplete_details": incomplete_details,
        "missing_ids": sorted(missing),
        "remaining_review_count": len(ids) - reviewed,
        "coverage_complete": reviewed == len(ids),
        "registered_count": len(ids),
        "accounted_for_count": active_accounted,
        "historical_registry_count": len(known_ids),
        "policy_excluded_ids": sorted(excluded_ids),
        "reviewed_count": reviewed,
        "blocked_count": blocked,
        "not_checked_count": len(missing),
        "max_blocked_count": max_blocked,
        "errors": errors,
        "warnings": warnings,
        "note": "Machine checks full-window scope and provenance fields, not the truth of real-world events. Reachable HTML, partial calendars, and unresolved relevant leads never count as full reviews.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issue", required=True)
    parser.add_argument("--registry", default="discovery_sources.json")
    parser.add_argument("--report", default="source-coverage-report.json")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    issue = json.loads(Path(args.issue).read_text(encoding="utf-8"))
    registry = json.loads(Path(args.registry).read_text(encoding="utf-8"))
    result = audit(issue, registry, strict=args.strict)
    dest = Path(args.report)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ready_for_source_coverage"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
