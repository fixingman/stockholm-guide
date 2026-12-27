"""Append-only public editorial evidence inbox. Never publishes or sends email.

Each packet is a small per-source JSON transaction. It is applied atomically to
a copy of the active draft; malformed/conflicting packets remain in the inbox
and are reported, without preventing valid packets from being processed.
The source audit is still authoritative. A receipt is not a completed review.
"""
import copy
import hashlib
import json
from datetime import timedelta
from pathlib import Path
from editorial_queue import discovery_urls
from source_coverage import audit, https, timestamp

SECTIONS = ("top3", "new_discoveries", "worth_reconsidering", "calendar_only_events")

def require(condition, message):
    if not condition:
        raise ValueError(message)

def urls(value, label):
    require(isinstance(value, list) and all(https(x) for x in value), label + " must contain public HTTPS URLs")
    return value

def unique(values):
    return list(dict.fromkeys(values))

def checked(value, now):
    t = timestamp(value)
    require(t is not None and -timedelta(minutes=10) <= now-t <= timedelta(hours=72),
            "missing, future or stale evidence timestamp")
    return t

def scope(d):
    return (str(d.get("issue_number")), d.get("window_start"), d.get("window_end"))

# Only explicitly reviewed semantic equivalents. Never use fuzzy matching
# or infer a completed review from a missing/unknown value.
REVIEW_METHOD_ALIASES = {
    "public original pages": "public_original_pages",
    "public browser": "public_browser",
    "public organizer calendar": "public_organizer_calendar",
    "direct listing and detail retrieval plus targeted discovery searches": "public_original_pages",
    "direct official homepage, seasonal programme, booking calendar and detail pages": "public_original_pages",
}
PAGINATION_ALIASES = {
    "exhausted": "window_exhausted",
    "window exhausted": "window_exhausted",
    "not applicable": "not_applicable",
}


def normalize_scan(raw):
    """Normalize documented aliases on a copy; retain raw packet/hash unchanged."""
    scan = copy.deepcopy(raw)
    changes = []
    def normalize(obj, key, aliases, field):
        value = obj.get(key)
        if isinstance(value, str):
            canonical = aliases.get(" ".join(value.casefold().split()))
            if canonical is not None and value != canonical:
                obj[key] = canonical
                changes.append({"field": field, "from": value, "to": canonical})
    normalize(scan, "review_method", REVIEW_METHOD_ALIASES, "source_scan.review_method")
    window_review = scan.get("window_review")
    if isinstance(window_review, dict):
        normalize(window_review, "pagination_status", PAGINATION_ALIASES, "source_scan.window_review.pagination_status")
    return scan, changes


def close_source(d, coverage, scan, sid, source, index, outstanding, now):
    """Closure can fail without discarding already validated partial evidence."""
    require(scan.get("status") in ("reviewed_leads", "reviewed_no_fit"), "inbox only promotes full reviews")
    require(not outstanding, "unresolved leads prevent completion")
    # New submissions still require recent actual evidence; an already accepted
    # same-window closure is not subsequently invalidated by age alone.
    checked(scan.get("checked_at"), now)
    checked_urls = urls(scan.get("checked_urls"), "source_scan.checked_urls")
    missing = [url for url in discovery_urls(source) if url not in checked_urls]
    require(not missing, "configured discovery index missing: " + ", ".join(missing))
    window_review = scan.get("window_review")
    require(isinstance(window_review, dict), "missing full-window review evidence")
    pages = urls(window_review.get("listing_pages"), "source_scan.window_review.listing_pages")
    require(set(pages) <= set(index[sid]["listing_pages"]), "scan listing pages lack checkpoint evidence")
    # Use the actual planning clock, not a persisted invented publication time.
    result = audit(dict(d, published_at=now.isoformat(), research_coverage={"source_scans": [scan]}),
                   {"sources": [source]}, strict=True, as_of=now, minimum_reviews=0)
    require(result["ready_for_source_coverage"] and result["reviewed_count"] == 1,
            "strict source audit failed: " + json.dumps(result["incomplete_details"]))
    scans = coverage.setdefault("source_scans", [])
    require(not any(x.get("source_id") == sid for x in scans),
            "existing source scan requires explicit canonical correction, not inbox overwrite")
    scans.append(scan)


def apply_packet(draft, registry, packet, receipt_id, digest, now):
    require(isinstance(packet, dict), "packet must be an object")
    require(scope(packet) == scope(draft), "packet issue/window mismatch")
    sources = {x["id"]: x for x in registry["sources"]}
    sid = packet.get("source_id")
    require(sid in sources, "unknown source")
    at = packet.get("checked_at")
    checked(at, now)
    finding = packet.get("finding")
    require(isinstance(finding, str) and len(finding.strip()) >= 20, "missing specific finding")
    pages = urls(packet.get("listing_pages", []), "listing_pages")
    leads = packet.get("leads", [])
    require(isinstance(leads, list), "leads must be a list")
    for lead in leads:
        require(isinstance(lead, dict) and https(lead.get("url")) and
                isinstance(lead.get("finding"), str) and len(lead["finding"].strip()) >= 12,
                "each lead needs original URL and specific finding")
        checked(lead.get("checked_at", at), now)
    require(bool(pages or leads), "no actual page or detail evidence")
    unresolved = urls(packet.get("unresolved_relevant_leads", []), "unresolved_relevant_leads")
    resolved = urls(packet.get("resolved_urls", []), "resolved_urls")
    require(set(resolved) <= {x["url"] for x in leads}, "resolved URLs must have specific detail evidence")
    require(not set(resolved) & set(unresolved), "lead cannot be resolved and unresolved")
    d = copy.deepcopy(draft)
    coverage = d["research_coverage"]
    receipts = coverage.setdefault("checkpoint_receipts", {})
    if receipt_id in receipts:
        require(receipts[receipt_id]["sha256"] == digest, "accepted checkpoint was modified")
        return d, False
    progress = d.setdefault("review_progress", {})
    index = progress.setdefault("index_checks", {})
    old = index.get(sid, {})
    require(isinstance(old, dict), "existing index record not an object")
    old_leads = old.get("leads", [])
    for lead in leads:
        entry = dict(lead, checked_at=lead.get("checked_at", at))
        if entry not in old_leads:
            old_leads.append(entry)
    outstanding = [x for x in unique(old.get("unresolved_relevant_leads", []) + unresolved) if x not in resolved]
    findings = old.get("finding", "")
    if finding not in findings:
        findings = (findings + "\n" + finding).strip()
    index[sid] = dict(old, checked_at=old.get("checked_at", at),
                      window_start=d["window_start"], window_end=d["window_end"],
                      listing_pages=unique(old.get("listing_pages", []) + pages),
                      finding=findings, leads=old_leads, unresolved_relevant_leads=outstanding,
                      latest_followup_at=max((old.get("latest_followup_at") or old.get("checked_at") or at, at),
                                             key=timestamp))
    partial = {"source_id": sid, "checked_at": at, "finding": finding,
               "candidate_urls": unique(pages + [x["url"] for x in leads]),
               "checkpoint_id": receipt_id}
    coverage.setdefault("partial_reviews", []).append(partial)
    attempt = progress.setdefault("attempts", {}).setdefault(sid, {})
    attempt["count"] = int(attempt.get("count", 0)) + 1
    attempt["last_obstacle"] = packet.get("last_obstacle") or ("Unresolved URLs remain" if outstanding else "Await full-window audit")
    pool = coverage.setdefault("eligible_verified_events", [])
    events = packet.get("events", [])
    require(isinstance(events, list), "events must be a list")
    for event in events:
        require(isinstance(event, dict) and event.get("source_id") == sid and https(event.get("url")), "invalid event or source")
        url = event["url"]
        require(url in {x["url"] for x in leads}, "event needs a documented detail lead")
        require(all(isinstance(event.get(k), str) and event[k].strip() for k in
                    ("title", "dates", "venue", "price", "description", "booking")), "event details incomplete")
        final = event.get("final_review")
        require(isinstance(final, dict) and final.get("organizer_source_url") == url and
                final.get("event_status") == "scheduled" and isinstance(final.get("booking_status"), str),
                "event needs original-page status; no inferred availability")
        checked(final.get("checked_at"), now)
        existing = [x for key in SECTIONS for x in d.get(key, []) if x.get("url") == url]
        prior_pool = [x for x in pool if x.get("url") == url]
        require(len(existing) == len(prior_pool) and len(existing) <= 1, "existing event pool mismatch or duplicates")
        if existing:
            require(existing[0].get("title") == event["title"], "existing URL title conflict")
            continue
        d.setdefault("calendar_only_events", []).append(event)
        pool.append({"source_id": sid, "title": event["title"], "url": url,
                     "verification_status": "verified_eligible"})
    scan = packet.get("source_scan")
    normalizations, closure_error = [], None
    full_review_accepted = False
    if scan is not None:
        # Conflicting scope or source is not a harmless formatting error.
        require(isinstance(scan, dict) and scan.get("source_id") == sid, "scan/source mismatch")
        window_review = scan.get("window_review")
        if isinstance(window_review, dict):
            for key in ("window_start", "window_end"):
                require(key not in window_review or window_review[key] == d[key],
                        "scan/packet window mismatch")
        scan, normalizations = normalize_scan(scan)
        try:
            close_source(d, coverage, scan, sid, sources[sid], index, outstanding, now)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            closure_error = str(exc)
            # The raw immutable packet, valid leads and event evidence remain.
            # Do not count this source as closed or bypass the strict audit.
            attempt["last_obstacle"] = "Source closure deferred: " + closure_error
        else:
            full_review_accepted = True
            attempt["last_obstacle"] = ""
    receipts[receipt_id] = {"sha256": digest, "source_id": sid, "checked_at": at,
                            "full_review_submitted": scan is not None,
                            "full_review_accepted": full_review_accepted,
                            "normalizations": normalizations}
    if closure_error is not None:
        receipts[receipt_id]["closure_error"] = closure_error
    return d, True

def apply_inbox(root, now):
    root = Path(root)
    draft_path = root/"issues/next-draft.json"
    draft = json.loads(draft_path.read_text(encoding="utf-8"))
    registry = json.loads((root/"discovery_sources.json").read_text(encoding="utf-8"))
    issue, start, end = scope(draft)
    folder = root/"research/checkpoints"/f"{issue}-{start}-to-{end}"
    accepted, rejected, pending = [], [], []
    normalized, closure_deferred = [], []
    for path in sorted(folder.glob("*/*.json")):
        receipt_id = path.relative_to(root).as_posix()
        digest = None
        try:
            raw = path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            require(len(raw) <= 256000, "packet exceeds 256 KB")
            prior = draft["research_coverage"].get("checkpoint_receipts", {}).get(receipt_id)
            if prior:
                require(prior["sha256"] == digest, "accepted checkpoint was modified")
                continue
            packet = json.loads(raw)
            require(isinstance(packet, dict) and packet.get("source_id") == path.parent.name,
                    "source folder mismatch")
            observed = checked(packet.get("checked_at"), now)
            pending.append((observed, receipt_id, digest, packet))
        except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
            rejected.append({"path": receipt_id, "sha256": digest, "error": str(exc)})
    # Packet filenames are arbitrary. A later resolution must not run before
    # an earlier discovery merely because its filename sorts first.
    for _, receipt_id, digest, packet in sorted(pending, key=lambda row: (row[0], row[1])):
        try:
            draft, applied = apply_packet(draft, registry, packet, receipt_id, digest, now)
            if applied:
                accepted.append(receipt_id)
                receipt = draft["research_coverage"]["checkpoint_receipts"][receipt_id]
                if receipt["normalizations"]:
                    normalized.append({"path": receipt_id, "changes": receipt["normalizations"]})
                if receipt.get("closure_error"):
                    closure_deferred.append({"path": receipt_id, "source_id": receipt["source_id"],
                                             "error": receipt["closure_error"]})
        except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
            rejected.append({"path": receipt_id, "sha256": digest, "error": str(exc)})
    if accepted:
        draft_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return {"accepted": accepted, "rejected": rejected,
            "normalized": normalized, "closure_deferred": closure_deferred}
