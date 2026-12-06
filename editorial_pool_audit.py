#!/usr/bin/env python3
"""Fail-closed check that genuine verified eligible events reach email OR calendar.

Source accounting is separate: 49 reviewed source rows alone cannot prove that
the resulting issue considered its discovered events. This test never
generates editorial decisions or turns anonymous HTTP links into events.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path, PurePosixPath
from source_coverage import timestamp, https
from urllib.parse import urlsplit, urlunsplit

SECTIONS = ("top3", "new_discoveries", "worth_reconsidering", "calendar_only_events")
EMAIL = SECTIONS[:3]


def event_id(event):
    url = event.get("url", "")
    try:
        p = urlsplit(url)
        if p.scheme != "https" or not p.netloc:
            return None
        normalized = urlunsplit((p.scheme, p.netloc.lower(), p.path.rstrip("/"), p.query, ""))
    except (TypeError, ValueError):
        return None
    return normalized


ROOT = Path(__file__).resolve().parent
VALID_BOOKING = {"available", "required_unverified", "not_required", "unknown"}
DETAIL_FIELDS = ("title", "dates", "venue", "price", "description", "booking")
SCHEDULE_FIELDS = ("dates", "venue", "event_start", "event_end", "session_end", "sessions", "visit_start", "visit_end")


def _scope(record):
    return (str(record.get("issue_number", "")), record.get("window_start"), record.get("window_end"))


def _accepted_packets(issue, source_id, root):
    """Read only matching immutable accepted packets; never promote raw leads."""
    scope = _scope(issue)
    if not all(isinstance(value, str) and value for value in scope):
        return
    prefix = ("research", "checkpoints", f"{scope[0]}-{scope[1]}-to-{scope[2]}", source_id)
    receipts = (issue.get("research_coverage") or {}).get("checkpoint_receipts") or {}
    if not isinstance(receipts, dict):
        return
    for path, receipt in receipts.items():
        if not isinstance(path, str) or not isinstance(receipt, dict) or receipt.get("source_id") != source_id:
            continue
        parts = PurePosixPath(path).parts
        if len(parts) != 5 or parts[:4] != prefix or not parts[-1].endswith(".json"):
            continue
        try:
            file = (root / path).resolve()
            if not file.is_relative_to(root.resolve()) or file.stat().st_size > 256000:
                continue
            raw = file.read_bytes()
            if hashlib.sha256(raw).hexdigest() != receipt.get("sha256"):
                continue
            packet = json.loads(raw)
            if (not isinstance(packet, dict) or _scope(packet) != scope
                    or packet.get("source_id") != source_id
                    or packet.get("checked_at") != receipt.get("checked_at")
                    or timestamp(packet.get("checked_at")) is None):
                continue
            yield packet
        except (OSError, ValueError, TypeError):
            continue


def _review_time(record, url):
    if not isinstance(record, dict):
        return None
    review = record.get("final_review")
    if not isinstance(review, dict) or review.get("organizer_source_url") != url:
        return None
    if review.get("event_status") != "scheduled" or review.get("booking_status") not in VALID_BOOKING:
        return None
    return timestamp(review.get("checked_at"))


def _specific_lead(packet, url):
    return any(isinstance(lead, dict) and lead.get("url") == url
               and isinstance(lead.get("finding"), str) and len(lead["finding"].strip()) >= 12
               and timestamp(lead.get("checked_at", packet.get("checked_at"))) is not None
               for lead in packet.get("leads", []))


def has_event_provenance(issue, entry, *, root=None):
    """Independent event evidence, not a full-window coverage assertion.

    Preserve the existing strict full-source candidate route. For incomplete
    sources only, require the exact eligible event in a hash-verified accepted
    same-window packet, not just a candidate URL or a page-read receipt.
    """
    source_id, url = entry.get("source_id"), entry.get("url")
    if not isinstance(source_id, str) or not source_id or not https(url):
        return False
    coverage = issue.get("research_coverage") or {}
    scans = [row for row in coverage.get("source_scans", []) if isinstance(row, dict)
             and row.get("source_id") == source_id]
    if any(row.get("status") == "reviewed_leads" and url in (row.get("candidate_urls") or [])
           for row in scans):
        return True
    # A completed scan contradicting the selected event needs an explicit
    # canonical correction; do not silently bypass its candidate accounting.
    if any(row.get("status") in ("reviewed_leads", "reviewed_no_fit") for row in scans):
        return False
    pool = [row for row in coverage.get("eligible_verified_events", []) if isinstance(row, dict)
            and row.get("source_id") == source_id and row.get("url") == url]
    if len(pool) != 1 or pool[0].get("verification_status") != "verified_eligible":
        return False
    if not all(isinstance(entry.get(k), str) and entry[k].strip() for k in DETAIL_FIELDS):
        return False
    checked = _review_time(entry, url)
    if checked is None:
        return False
    progress = (issue.get("review_progress") or {}).get("index_checks", {}).get(source_id, {})
    if url in (progress.get("unresolved_relevant_leads") or []):
        return False
    packets = list(_accepted_packets(issue, source_id, Path(root) if root is not None else ROOT))
    for packet in packets:
        if not _specific_lead(packet, url):
            continue
        for original in packet.get("events", []):
            if (not isinstance(original, dict) or original.get("source_id") != source_id
                    or original.get("url") != url or original.get("title") != pool[0].get("title")
                    or not all(isinstance(original.get(k), str) and original[k].strip() for k in DETAIL_FIELDS)):
                continue
            original_checked = _review_time(original, url)
            if original_checked is None or checked < original_checked:
                continue
            # Keep verified schedule/location bound to evidence. A genuine
            # correction needs another accepted event packet, not invented dates.
            if any(entry.get(k) != original.get(k) for k in SCHEDULE_FIELDS):
                continue
            if url in (packet.get("unresolved_relevant_leads") or []):
                # Older packets could contain an event and still flag its URL
                # unresolved. Require a later accepted exact-URL resolution.
                if not any(timestamp(p["checked_at"]) >= timestamp(packet["checked_at"])
                           and url in (p.get("resolved_urls") or [])
                           and _specific_lead(p, url) for p in packets):
                    continue
            return True
    return False


def audit(issue, *, comparison=None, root=None):
    errors = []
    pool = (issue.get("research_coverage") or {}).get("eligible_verified_events")
    if not isinstance(pool, list) or not pool:
        errors.append("Missing nonempty research_coverage.eligible_verified_events: source scans alone are not an event pool")
        pool = []
    selection = [(section, event) for section in SECTIONS for event in issue.get(section, [])]
    selected_ids = [event_id(e) for _, e in selection]
    selected = {x for x in selected_ids if x}
    if len(selected) != len([x for x in selected_ids if x]):
        errors.append("Duplicate original event URLs across newsletter/calendar sections")
    pool_ids = []
    for event in pool:
        if not isinstance(event, dict):
            errors.append("Invalid eligible event record")
            continue
        key = event_id(event)
        if not key or not event.get("title") or not event.get("source_id"):
            errors.append("Eligible events need original HTTPS URL, title, and source_id")
            continue
        if event.get("verification_status") != "verified_eligible":
            errors.append(f"{key}: eligibility not explicitly verified")
        entry = next((e for _, e in selection if e.get("url") == event["url"]
                      and e.get("source_id") == event["source_id"]), event)
        if not has_event_provenance(issue, entry, root=root):
            errors.append(f"{key}: no matching full-source candidate or accepted exact-event checkpoint evidence")
        pool_ids.append(key)
    if len(set(pool_ids)) != len(pool_ids):
        errors.append("Duplicate original URLs within eligible verified pool")
    missing = sorted(set(pool_ids) - selected)
    unaccounted = sorted(selected - set(pool_ids))
    if missing:
        errors.append(f"Verified eligible events omitted from BOTH email and calendar: {missing}")
    if unaccounted:
        errors.append(f"Selected events absent from eligible verified pool: {unaccounted}")
    extras = issue.get("calendar_only_events")
    if not isinstance(extras, list):
        errors.append("Missing calendar_only_events list (empty allowed only when all verified eligible events are in email)")
        extras = []
    if comparison is not None:
        prior = {event_id(e) for section in SECTIONS for e in comparison.get(section, [])}
        new = sorted(selected - prior)
        if not new:
            errors.append("Owner rehearsal reuses ALL original issue event URLs; not a fresh source-to-selection test")
        if not extras:
            errors.append("Owner full-source rehearsal has zero calendar-only events; it does not exercise wider calendar handoff")
    else:
        new = []
    return {"ok": not errors, "errors": errors,
            "eligible_verified": len(pool_ids), "selected": len(selected),
            "newsletter": sum(len(issue.get(s, [])) for s in EMAIL),
            "calendar_only": len(extras), "new_vs_reference": len(new),
            "missing_from_outputs": missing, "unaccounted_selections": unaccounted}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--issue", required=True)
    p.add_argument("--comparison")
    p.add_argument("--report", default="release/editorial-pool-report.json")
    args = p.parse_args()
    issue = json.loads(Path(args.issue).read_text())
    comparison = json.loads(Path(args.comparison).read_text()) if args.comparison else None
    result = audit(issue, comparison=comparison)
    target = Path(args.report)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
