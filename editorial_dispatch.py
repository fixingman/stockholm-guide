"""Compact bounded job dispatch for short scheduled research runs.

The full queue remains authoritative. Dispatch never marks a review complete.
"""
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path
from editorial_pool_audit import audit as pool_audit
from source_coverage import audit as source_audit, timestamp

def make_dispatch(result, draft, raw, current, registry, now, *, root=None):
    q = result["queue"]
    release = datetime.fromisoformat(result["planned_publication"])
    end = (release + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    progress = draft.get("review_progress", {}).get("index_checks", {})
    receipts = draft.get("research_coverage", {}).get("checkpoint_receipts", {})
    pending = q["pending_sources"]
    by_id = {src["id"]: src for src in registry["sources"]}
    # Prefer the completion lane but rotate after durable partial receipts.
    # An unresolved source remains in the queue; it never becomes complete
    # merely because it was attempted.
    touched = {r["source_id"]: 0 for r in receipts.values()}
    for r in receipts.values():
        touched[r["source_id"]] += 1
    ranked = sorted(enumerate(pending), key=lambda x: (
        x[1].get("research_tier") == "fallback",
        touched.get(x[1]["source_id"], 0),
        0 if x[1].get("priority_lane") == "completion" else 1, x[0]))
    jobs = []
    for _, entry in ranked[:3]:
        sid = entry["source_id"]
        old = progress.get(sid, {})
        hints = entry.get("resume_hint") or {}
        # Keep the actual saved timestamps and unresolved URLs. Full source
        # evidence is still in the draft; this is a bounded first page set.
        unresolved = hints.get("unresolved_relevant_leads") or []
        known = {x.get("url"): x for x in old.get("leads", []) if isinstance(x, dict)}
        candidate = next((u for u in unresolved if u not in known), None)
        examined = set(hints.get("examined_listing_pages") or [])
        unexamined = [url for url in entry.get("discovery_urls", []) if url not in examined]
        if candidate is None:
            candidate = next(iter(unexamined), next(iter(unresolved), entry["official_calendar_url"]))
        jobs.append({"source_id":sid, "official_url":entry["official_calendar_url"],
                     "first_page_url":candidate, "discovery_urls":entry.get("discovery_urls", []),
                     "saved_lead":known.get(candidate), "saved_checked_at":old.get("checked_at"),
                     "unexamined_discovery_urls":unexamined,
                     "last_obstacle":entry.get("last_obstacle"),
                     "editorial_instructions":by_id[sid].get("editorial_instructions",""),
                     "unresolved_count":len(unresolved), "remaining_urls":unresolved,
                     "next_action":"Open first_page_url and persist actual new evidence before more research.",
                     "packet_directory":f"research/checkpoints/{q['issue_number']}-{q['window_start']}-to-{q['window_end']}/{sid}/"})
    planning = source_audit(dict(draft, published_at=now.isoformat()), registry, strict=True, as_of=now)
    pool = pool_audit(draft, root=root)
    return {"issue_number":q["issue_number"],"window_start":q["window_start"],"window_end":q["window_end"],
            "action":result["action"],"planned_publication":result["planned_publication"],
            "active_until":end.isoformat(),"generated_at":now.isoformat(),
            "draft_blob_sha":hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest(),
            "current_window_start":current.get("window_start"),"current_window_end":current.get("window_end"),
            "reviewed_count":planning["reviewed_count"],"registered_count":planning["registered_count"],
            "pending_count":q["pending_count"],"actionable_count":q["actionable_count"],
            "historical_registry_count":q.get("historical_registry_count", q["registry_count"]),
            "policy_deferred_sources":q.get("policy_deferred_sources", []),"jobs":jobs,
            "publication_minimum_met":planning["ready_for_source_coverage"],
            "pool_audit_ok":pool["ok"],"pool_audit_errors":pool["errors"],
            "note":"One durable page-set checkpoint is the first milestone, not a run cap. Continue if possible. No publication authorization."}

def write_dispatch(root, result, now):
    root=Path(root)
    raw=(root/"issues/next-draft.json").read_bytes()
    load=lambda path:json.loads((root/path).read_text(encoding="utf-8"))
    dispatch=make_dispatch(result,json.loads(raw),raw,load("issues/current.json"),load("discovery_sources.json"),now,root=root)
    (root/"research/editorial-dispatch.json").write_text(json.dumps(dispatch,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
