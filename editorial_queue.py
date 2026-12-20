#!/usr/bin/env python3
"""Derive the next work from the canonical editorial draft; no new state store.

A probe is not evidence. Valid source records must satisfy the existing strict
source audit. Missing/invalid rows stay in the queue; from Issue 009 age alone
is a separate freshness signal, not loss of completed coverage. A documented blocked
source is distinct from a genuine review, and never counted as reviewed.
"""
import argparse
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from source_coverage import audit, BLOCKED, issue_index, MINIMUM_REVIEWED_SOURCES, timestamp, active_source, research_tier


def discovery_urls(src):
    """Expose every explicitly configured public discovery index, not just primary."""
    urls = [src["official_calendar_url"]]
    for key in ("official_calendar_en_url", "organizer_ticket_calendar_url"):
        if src.get(key):
            urls.append(src[key])
    urls.extend(src.get("additional_discovery_urls") or [])
    urls.extend(src.get("alternate_public_research_urls") or [])
    return list(dict.fromkeys(urls))


def resume_hint(check, draft, now):
    """Planning hints only; never convert partial evidence into a valid source scan."""
    if not isinstance(check, dict):
        return None
    checked = timestamp(check.get("checked_at"))
    if (not checked or not timedelta(0) <= now-checked <= timedelta(hours=72)
        or any(check.get(k) != draft.get(k) for k in ("window_start", "window_end"))
        or not check.get("listing_pages")):
        return None
    unresolved = check.get("unresolved_relevant_leads")
    return {"checked_at": check["checked_at"],
            "examined_listing_pages": check["listing_pages"],
            "unresolved_relevant_leads": unresolved if isinstance(unresolved, list) else None,
            "instruction": "Reuse actual same-window facts; resolve outstanding leads and missing discovery pages first. Recheck mutable booking/status and final freshness as required."}


def plan(draft, registry, *, now=None, limit=5, attempted_this_run=()):
    now = now or datetime.now(timezone.utc)
    attempted_this_run = set(attempted_this_run)
    all_sources = registry["sources"]
    all_ids = [s["id"] for s in all_sources]
    sources = [s for s in all_sources if active_source(s, draft)]
    ids = [s["id"] for s in sources]
    if not ids or len(set(all_ids)) != len(all_ids):
        raise ValueError("Invalid or duplicate source registry")
    coverage = draft.get("research_coverage") or {}
    scans = coverage.get("source_scans") or []
    progress = draft.get("review_progress") or {}
    attempts = progress.get("attempts") or {}
    index_checks = progress.get("index_checks") or {}
    reviewed, blocked, pending = [], [], []
    deferred = [{"source_id": s["id"], "research_tier": research_tier(s, draft),
                 "reason": "retired" if research_tier(s, draft) == "retired" else "outside configured season"}
                for s in all_sources if not active_source(s, draft)]
    by_id = {s["id"]: s for s in sources}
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
            "research_tier": research_tier(src, draft),
            "official_calendar_url": src["official_calendar_url"],
            "discovery_urls": discovery_urls(src),
            "reason": "partial review" if key in index_checks else ("unreviewed" if not rows else "incomplete or invalid full-window review"),
            "resume_hint": resume_hint(index_checks.get(key), draft, now),
            "prior_index_check": index_checks.get(key),
            "source_packet": "research/source-packets/" + key + ".json",
            "attempts": int(attempt.get("count", 0)),
            "last_obstacle": attempt.get("last_obstacle"),
        })
    # An inaccessible source must not prevent every other source being reached.
    # Work on least-attempted sources first; tie-break by registry order.
    pending.sort(key=lambda p: (p["attempts"], ids.index(p["source_id"])))
    # Close actionable partials while retaining discovery capacity. This is
    # a priority heuristic, not evidence that a source is almost complete.
    def completion_rank(item):
        check = item.get("prior_index_check") or {}
        leads = {x.get("url") for x in check.get("leads", [])
                 if isinstance(x, dict) and x.get("url")}
        return (-min(len(leads), 20), -len(item["resume_hint"]["examined_listing_pages"]),
                item["attempts"], ids.index(item["source_id"]))
    resumable = sorted((p for p in pending if p.get("resume_hint")),
                       key=completion_rank)
    completion_ids = {p["source_id"] for p in resumable}
    discovery = [p for p in pending if p["source_id"] not in completion_ids]
    pending = []
    while resumable or discovery:
        # Up to three continuation slots per six-source wave, with untouched
        # and hard-to-reach sources advancing alongside them.
        for lane in (resumable, discovery):
            for _ in range(min(3, len(lane))):
                item = lane.pop(0)
                item["priority_lane"] = "completion" if item["source_id"] in completion_ids else "discovery"
                pending.append(item)
    allowed_blocked = max(2, len(ids)//5)
    # Blocked sources are never reviewed. Retry them after ordinary pending
    # work, or earlier on a later pass if the worker has attempted the rest.
    # A validated fallback block is a terminal scheduling state for this issue,
    # not a successful review. Core blocked sources still retry normally.
    fallback_blocked = {key for key in blocked if research_tier(by_id[key], draft) == "fallback"}
    deferred.extend({"source_id": key, "research_tier": "fallback",
                     "reason": "documented blocked_after_retry; retry next issue"}
                    for key in blocked if key in fallback_blocked)
    pending.extend({
        "source_id": key,
        "research_tier": research_tier(by_id[key], draft),
        "reason": "blocked-source budget exceeded" if len(blocked) > allowed_blocked else "retry documented blocked source via official alternatives",
        "official_calendar_url": sources[ids.index(key)]["official_calendar_url"],
        "discovery_urls": discovery_urls(sources[ids.index(key)]),
        "source_packet": "research/source-packets/" + key + ".json",
        "prior_index_check": index_checks.get(key),
        "resume_hint": resume_hint(index_checks.get(key), draft, now),
        "attempts": int((attempts.get(key) or {}).get("count", 0)),
        "last_obstacle": (attempts.get(key) or {}).get("last_obstacle"),
    } for key in blocked if key not in fallback_blocked)
    # Mandatory core and in-season work precedes technically difficult fallbacks.
    pending.sort(key=lambda item: item.get("research_tier") == "fallback")
    complete = not pending and len(reviewed) == len(ids)
    # The first wave is a convenience, never a run boundary. A worker can
    # supply its run-local attempted IDs to get the next distinct work without
    # dropping pending sources or re-reviewing the same obstacle immediately.
    actionable = [p for p in pending if p["source_id"] not in attempted_this_run]
    waves = [actionable[i:i+6] for i in range(0, len(actionable), 6)]
    publication_coverage = audit(dict(draft, published_at=now.isoformat()), registry, strict=True, as_of=now)
    # Operational research milestone is distinct from the fail-closed release gate.
    # Keep researching at 18 rather than treating it as the editorial finish line.
    milestone = min(len(ids), 30) if (issue_index(draft) or 0) >= 9 else min(len(ids), MINIMUM_REVIEWED_SOURCES)
    milestone_met = len(reviewed) >= milestone
    return {
        "operational_review_milestone": milestone,
        "operational_milestone_met": milestone_met,
        "reviews_to_milestone": max(0, milestone - len(reviewed)),
        "publication_minimum_met": publication_coverage["ready_for_source_coverage"],
        "minimum_reviewed_count": MINIMUM_REVIEWED_SOURCES,
        "target_reviewed_count": len(ids),
        "issue_number": draft.get("issue_number"),
        "window_start": draft.get("window_start"),
        "window_end": draft.get("window_end"),
        "stage": "CURATE" if (publication_coverage["ready_for_source_coverage"] and milestone_met) or complete else "REVIEW",
        "registry_count": len(ids),
        "reviewed_count": len(reviewed),
        "fresh_reviewed_count": publication_coverage.get("fresh_reviewed_count", len(reviewed)),
        "freshness_recheck_ids": publication_coverage.get("freshness_recheck_ids", []),
        "blocked_count": len(blocked),
        "pending_count": len(ids) - len(reviewed),
        "historical_registry_count": len(all_ids),
        "policy_deferred_count": len(deferred),
        "policy_deferred_sources": deferred,
        "reviewed_ids": reviewed,
        "blocked_ids": blocked,
        "next_sources": pending[:limit],
        "research_batch": actionable[:6],
        "research_waves": waves,
        "actionable_count": len(actionable),
        "attempted_this_run_ids": [key for key in ids if key in attempted_this_run],
        "remaining_review_ids": [key for key in ids if key not in reviewed],
        "batch_note": "Execute all actionable waves. Reload the canonical draft after each checkpoint. Retired, out-of-season and validated fallback-blocked sources are explicitly deferred; they are not completed reviews.",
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
    p.add_argument("--attempted-this-run", action="append", default=[], metavar="SOURCE_ID",
                   help="Exclude a source only from this run\u0027s actionable waves; it stays pending.")
    args = p.parse_args()
    data = plan(json.loads(Path(args.draft).read_text()),
                json.loads(Path(args.registry).read_text()), limit=args.limit,
                attempted_this_run=args.attempted_this_run)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        dest = Path(args.output)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()
