#!/usr/bin/env python3
"""Derive the next work from the canonical editorial draft; no new state store.

A probe is not evidence. Valid source records must satisfy the existing strict
source audit. Missing/stale/invalid rows stay in the queue. A documented blocked
source is distinct from a genuine review, and never counted as reviewed.
"""
import argparse
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from source_coverage import audit, BLOCKED, issue_index, MINIMUM_REVIEWED_SOURCES


def plan(draft, registry, *, now=None, limit=5):
    now = now or datetime.now(timezone.utc)
    sources = registry["sources"]
    ids = [s["id"] for s in sources]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Invalid or duplicate source registry")
    coverage = draft.get("research_coverage") or {}
    scans = coverage.get("source_scans") or []
    progress = draft.get("review_progress") or {}
    attempts = progress.get("attempts") or {}
    index_checks = progress.get("index_checks") or {}
    reviewed, blocked, pending = [], [], []
    for src in sources:
        key = src["id"]
        rows = [s for s in scans if isinstance(s, dict) and s.get("source_id") == key]
        # Use current time as planning horizon, not as fabricated review time.
        # Final release still applies the full audit against actual publication.
        candidate = dict(draft, published_at=now.isoformat(),
                         research_coverage={"source_scans": rows})
        result = audit(candidate, {"sources": [src]}, strict=True, as_of=now, minimum_reviews=0)
        if len(rows) == 1 and result["ready_for_source_coverage"] and result["reviewed_count"] + result["blocked_count"] == 1 and (issue_index(draft) or 0) >= 6:
            (blocked if rows[0]["status"] == BLOCKED else reviewed).append(key)
            continue
        attempt = attempts.get(key) or {}
        pending.append({
            "source_id": key,
            "official_calendar_url": src["official_calendar_url"],
            "reason": "unreviewed" if not rows else "incomplete, invalid or stale full-window review",
            "prior_index_check": index_checks.get(key),
            "source_packet": "research/source-packets/" + key + ".json",
            "attempts": int(attempt.get("count", 0)),
            "last_obstacle": attempt.get("last_obstacle"),
        })
    # An inaccessible source must not prevent every other source being reached.
    # Work on least-attempted sources first; tie-break by registry order.
    pending.sort(key=lambda p: (p["attempts"], ids.index(p["source_id"])))
    allowed_blocked = max(2, len(ids)//5)
    if len(blocked) > allowed_blocked:
        pending.extend({
            "source_id": key, "reason": "blocked-source budget exceeded",
            "official_calendar_url": sources[ids.index(key)]["official_calendar_url"],
            "attempts": int((attempts.get(key) or {}).get("count", 0)),
        } for key in blocked)
    complete = not pending and len(reviewed) + len(blocked) == len(ids)
    publication_coverage = audit(dict(draft, published_at=now.isoformat()), registry, strict=True, as_of=now)
    return {
        "publication_minimum_met": publication_coverage["ready_for_source_coverage"],
        "minimum_reviewed_count": MINIMUM_REVIEWED_SOURCES,
        "target_reviewed_count": len(ids),
        "issue_number": draft.get("issue_number"),
        "window_start": draft.get("window_start"),
        "window_end": draft.get("window_end"),
        "stage": "CURATE" if publication_coverage["ready_for_source_coverage"] or complete else "REVIEW",
        "registry_count": len(ids),
        "reviewed_count": len(reviewed),
        "blocked_count": len(blocked),
        "pending_count": len(pending),
        "reviewed_ids": reviewed,
        "blocked_ids": blocked,
        "next_sources": pending[:limit],
        "pending_sources": pending,
        "coverage_complete": complete,
        "note": "Planning only: release requires the unchanged strict source and event-pool audits, real image review and delivery validation.",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--draft", default="issues/next-draft.json")
    p.add_argument("--registry", default="discovery_sources.json")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--output")
    args = p.parse_args()
    data = plan(json.loads(Path(args.draft).read_text()),
                json.loads(Path(args.registry).read_text()), limit=args.limit)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        dest = Path(args.output)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()
