"""Prepare the weekly edition without editorial or delivery side effects."""
import argparse
import hashlib
import json
from datetime import datetime, date, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from editorial_queue import plan

ZONE = ZoneInfo("Europe/Stockholm")
# Existing Sunday Release task starts at 09:00 Stockholm; 15:00 is recovery.
RELEASE_HOUR = 9
# Exact protected rehearsal, independently recorded as completed in runbook.
COMPLETED_OWNER_WINDOWS = {("006", "2026-11-29", "2026-12-12")}
MONTHS = "January February March April May June July August September October November December".split()

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")

def window(now):
    if now.utcoffset() is None:
        raise ValueError("Timezone-aware clock required")
    local = now.astimezone(ZONE)
    start = local.date() + timedelta(days=(6-local.weekday()) % 7)
    release = datetime.combine(start, time(RELEASE_HOUR), ZONE)
    opens = release.astimezone(timezone.utc)-timedelta(hours=72)
    # All Sunday is available for recovery, including after the morning release.
    return start, start+timedelta(days=13), release, now >= opens

def edition_number(d):
    return int(d["issue_number"])

def archive(root, draft_path, draft):
    start, end = (date.fromisoformat(draft[k]).isoformat() for k in ("window_start","window_end"))
    number = f"{edition_number(draft):03d}"
    dest = root/"issues"/"archive"/f"issue-{number}-{start}-to-{end}.json"
    original = draft_path.read_bytes()
    if dest.exists():
        if dest.read_bytes() != original:
            raise RuntimeError(f"Archive collision: {dest}; preserve both, investigate")
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as f:
            f.write(original)
    return dest

def prepare(root, now):
    root = Path(root)
    draft_path = root/"issues"/"next-draft.json"
    current = read(root/"issues"/"current.json")
    draft = read(draft_path)
    registry = read(root/"discovery_sources.json")
    start,end,release,active = window(now)
    target = (start.isoformat(),end.isoformat())
    def scope(d):
        return d.get("window_start"),d.get("window_end")
    result = {"window_start":target[0],"window_end":target[1],
              "planned_publication":release.isoformat()}
    if not active:
        return dict(result, action="OUTSIDE_WINDOW")
    if scope(current)==target:
        return dict(result, action="ALREADY_PUBLISHED")
    if scope(draft)==target:
        result["action"]="RESUME"
    else:
        if date.fromisoformat(draft["window_start"]) >= start:
            raise RuntimeError("Unexpected future or mismatched draft window")
        owner_key=(str(draft.get("issue_number")), *scope(draft))
        if (draft.get("release_mode")=="owner_only"
            and owner_key not in COMPLETED_OWNER_WINDOWS
            and now.astimezone(ZONE).date() < start):
            return dict(result, action="PROTECTED_OWNER_DRAFT")
        saved=archive(root,draft_path,draft)
        number=f"{max(edition_number(draft),edition_number(current))+1:03d}"
        draft={"schema_version":1,"draft_status":"research_in_progress",
               "issue_number":number,
               "date_range":f"{start.day} {MONTHS[start.month-1]}–{end.day} {MONTHS[end.month-1]} {end.year}",
               "window_start":target[0],"window_end":target[1],
               "draft_created_at":now.isoformat(),
               "release_mode":"production","rehearsal":False,"visual_test":False,
               "intro":"","disclaimer":"","top3":[],"new_discoveries":[],
               "worth_reconsidering":[],"calendar_only_events":[],"unavailable":[],
               "research_coverage":{"source_scans":[],"eligible_verified_events":[],
                                    "registry_count":len(registry["sources"]),"partial_reviews":[]},
               "review_progress":{"attempts":{},"index_checks":{}},
               "draft_notes":["Fresh edition; no inherited review evidence. Publication time and editorial completeness require actual release checks."]}
        write(draft_path,draft)
        result.update(action="INITIALIZED",archive=str(saved.relative_to(root)))
    queue=plan(draft,registry,now=now,limit=len(registry["sources"]))
    # The full source audit in editorial_queue remains authoritative.
    result["queue"]=queue
    result["draft_sha256"]=hashlib.sha256(draft_path.read_bytes()).hexdigest()
    result["registry_sha256"]=hashlib.sha256((root/"discovery_sources.json").read_bytes()).hexdigest()
    result["generated_at"]=now.isoformat()
    return result

def evidence_fingerprint(draft, reviewed_ids):
    """Fingerprint saved evidence, not run counters, timestamps or status notes.

    This detects recorded progress; it cannot certify that a researcher's
    factual claims are true. The strict release audits remain authoritative.
    """
    def stable(value):
        if isinstance(value, dict):
            return {k: stable(v) for k, v in value.items()
                    if k not in {"checked_at", "latest_followup_at", "resolution_checked_at",
                                 "resolved_at", "generated_at", "captured_at", "reviewer"}}
        if isinstance(value, list):
            rows = {json.dumps(stable(x), ensure_ascii=False, sort_keys=True) for x in value}
            return sorted(rows)
        return value

    coverage = draft.get("research_coverage") or {}
    checks = (draft.get("review_progress") or {}).get("index_checks") or {}
    partials = {}
    for key, check in checks.items():
        if not isinstance(check, dict):
            continue
        leads = [x for x in check.get("leads", []) if isinstance(x, dict) and x.get("url")]
        pages = check.get("listing_pages") or []
        if leads or pages:
            partials[key] = {"leads": leads, "listing_pages": pages,
                             "unresolved": check.get("unresolved_relevant_leads")}
    scans = [s for s in coverage.get("source_scans", []) if isinstance(s, dict)
             and s.get("source_id") in reviewed_ids]
    material = {"reviewed_ids": sorted(reviewed_ids), "scans": scans,
                "eligible_events": coverage.get("eligible_verified_events", []),
                "partials": partials}
    payload = json.dumps(stable(material), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def observe(root, result, now):
    """Independent liveness gate; a model saying 'completed' is not evidence."""
    if result["action"] not in ("RESUME", "INITIALIZED"):
        return False
    root = Path(root)
    state_path = root/"research"/"editorial-worker-state.json"
    draft_path = root/"issues"/"next-draft.json"
    digest = hashlib.sha256(draft_path.read_bytes()).hexdigest()
    prior = read(state_path) if state_path.exists() else {}
    local = now.astimezone(ZONE)
    queue = result["queue"]
    reviewed = queue["reviewed_ids"]
    evidence = evidence_fingerprint(read(draft_path), reviewed)
    same_day_window = (prior.get("window_start")==result["window_start"]
                       and prior.get("observation_date")==local.date().isoformat())
    # Migrate an unchanged old draft without erasing its recorded stall clock.
    same_evidence = same_day_window and (
        prior.get("evidence_sha256")==evidence or
        ("evidence_sha256" not in prior and prior.get("draft_sha256")==digest))
    unchanged_since = prior.get("unchanged_since", now.isoformat()) if same_evidence else now.isoformat()
    previously_reviewed = set(prior.get("reviewed_ids", []))
    new_reviews = set(reviewed)-previously_reviewed
    if same_day_window and "reviewed_ids" in prior and not new_reviews:
        closure_since = prior.get("closure_unchanged_since", unchanged_since)
    elif same_day_window and "reviewed_ids" not in prior and same_evidence:
        closure_since = unchanged_since
    else:
        closure_since = now.isoformat()
    morning = datetime.combine(local.date(), time(9), ZONE)
    elapsed = now-max(datetime.fromisoformat(unchanged_since), morning)
    closure_elapsed = now-max(datetime.fromisoformat(closure_since), morning)
    reasons = []
    if 9 <= local.hour <= 22 and queue["pending_count"] > 0:
        if elapsed >= timedelta(hours=3):
            reasons.append("NO_NEW_SAVED_RESEARCH_EVIDENCE_FOR_3H")
        if not queue["publication_minimum_met"] and closure_elapsed >= timedelta(hours=3):
            reasons.append("NO_ADDITIONAL_VALID_SOURCE_REVIEW_FOR_3H_BELOW_MINIMUM")
    stalled = bool(reasons)
    write(state_path, {"draft_sha256": digest, "evidence_sha256": evidence,
                       "unchanged_since": unchanged_since,
                       "closure_unchanged_since": closure_since,
                       "window_start": result["window_start"],
                       "observation_date": local.date().isoformat(),
                       "observed_at": now.isoformat(),
                       "reviewed_ids": reviewed, "reviewed_count": len(reviewed),
                       "pending_count": queue["pending_count"],
                       "publication_minimum_met": queue["publication_minimum_met"],
                       "stalled": stalled, "stall_reasons": reasons})
    return stalled


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",default=".")
    parser.add_argument("--now",help="Explicit ISO timestamp for tests")
    args=parser.parse_args()
    now=datetime.fromisoformat(args.now) if args.now else datetime.now(timezone.utc)
    result=prepare(args.root,now)
    result["stalled"]=observe(args.root,result,now)
    write(Path(args.root)/"research"/"editorial-work-queue.json",result)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 2 if result["stalled"] else 0

if __name__=="__main__":
    raise SystemExit(main())
