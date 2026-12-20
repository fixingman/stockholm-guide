"""Prepare the weekly edition without editorial or delivery side effects."""
import argparse
import hashlib
import json
from datetime import datetime, date, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from editorial_queue import plan
from editorial_checkpoint import apply_inbox
from editorial_dispatch import write_dispatch, release_cutoff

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

def effective_window(now, draft, current):
    """Recover the immediately next unpublished production edition, not an obsolete draft."""
    regular = window(now)
    try:
        start = date.fromisoformat(draft["window_start"])
        end = date.fromisoformat(draft["window_end"])
        prior = date.fromisoformat(current["window_start"])
        sequential = (edition_number(draft) == edition_number(current) + 1
                      and start == prior + timedelta(days=7)
                      and end == start + timedelta(days=13)
                      and start.weekday() == 6)
    except (KeyError, TypeError, ValueError):
        return regular
    today = now.astimezone(ZONE).date()
    if (sequential and draft.get("release_mode") == "production"
            and draft.get("rehearsal") is False and draft.get("visual_test") is False
            and start < today <= end):
        return start, end, datetime.combine(start, time(RELEASE_HOUR), ZONE), True
    return regular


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

def completed_owner_windows(root):
    """Only recorded, independently verified deliveries release a protected draft."""
    path = Path(root) / "issues" / "owner-rehearsal-history.json"
    records = read(path).get("records", []) if path.exists() else []
    return COMPLETED_OWNER_WINDOWS | {
        (str(r["issue_number"]), r["window_start"], r["window_end"])
        for r in records if r.get("delivery_verified") is True
        and r.get("source_commit_sha") and r.get("html_sha256")
    }

def prepare(root, now):
    root = Path(root)
    draft_path = root/"issues"/"next-draft.json"
    current = read(root/"issues"/"current.json")
    draft = read(draft_path)
    registry = read(root/"discovery_sources.json")
    start,end,release,active = effective_window(now, draft, current)
    target = (start.isoformat(),end.isoformat())
    def scope(d):
        return d.get("window_start"),d.get("window_end")
    result = {"window_start":target[0],"window_end":target[1],
              "planned_publication":release.isoformat(),\n              "late_recovery":active and start < now.astimezone(ZONE).date(),\n              "active_until":datetime.combine((end if active and start < now.astimezone(ZONE).date() else start)+timedelta(days=1), time(0), ZONE).isoformat()}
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
            and owner_key not in completed_owner_windows(root)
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

def scope_snapshot(root, result, now):
    """Compact authoritative schedule/scope; no volatile timestamps or private data."""
    root = Path(root)
    current = read(root / "issues/current.json")
    raw = (root / "issues/next-draft.json").read_bytes()
    draft = json.loads(raw)
    start, end, release, _ = effective_window(now, draft, current)
    target = (start.isoformat(), end.isoformat())
    def matches(issue):
        return (issue.get("window_start"), issue.get("window_end")) == target
    number = (current["issue_number"] if matches(current) else
              draft["issue_number"] if matches(draft) else
              f"{max(edition_number(draft), edition_number(current)) + 1:03d}")
    return {
        "schema_version": 1,
        "action": result["action"],
        "target_issue": number,
        "window_start": target[0],
        "window_end": target[1],
        "preparation_opens_at": (release.astimezone(timezone.utc)-timedelta(hours=72)).astimezone(ZONE).isoformat(),
        "planned_publication": release.isoformat(),
        "active_until": result["active_until"],\n        "late_recovery": result["late_recovery"],
        "current_issue": current["issue_number"],
        "draft_issue": draft["issue_number"],
        "draft_blob_sha": hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest(),
        "draft_path": "issues/next-draft.json",
        "queue_path": "research/editorial-work-queue.json",
        "dispatch_path": "research/editorial-dispatch.json",
        "note": "Scope only, not release authorization. Read current time and actual draft; stale scope/dispatch cannot authorize a wrong window."
    }


def observe(root, result, now):
    """Report a stall after 3 hours with no canonical draft changes; no fake reviews."""
    if result["action"] not in ("RESUME","INITIALIZED"):
        return False
    root=Path(root)
    state_path=root/"research"/"editorial-worker-state.json"
    digest=hashlib.sha256((root/"issues"/"next-draft.json").read_bytes()).hexdigest()
    prior=read(state_path) if state_path.exists() else {}
    local=now.astimezone(ZONE)
    same=(prior.get("draft_sha256")==digest and prior.get("observation_date")==local.date().isoformat())
    since=prior["unchanged_since"] if same else now.isoformat()
    # Stall observation is diagnostic, not a reason to run another editor.
    # Overnight inactivity is not a failed research run.
    morning=datetime.combine(local.date(),time(9),ZONE)
    effective_since=max(datetime.fromisoformat(since),morning)
    stalled=(9 <= local.hour <= 22
             and not result["queue"]["publication_minimum_met"]
             and now-effective_since>=timedelta(hours=3))
    # Byte changes alone (partial updates, timestamp churn) must not hide a
    # stalled completion lane. Independently track genuine review-ID gains.
    queue = result["queue"]
    reviewed = set(queue["reviewed_ids"])
    same_window_day = (prior.get("window_start") == result["window_start"] and
                       prior.get("observation_date") == local.date().isoformat())
    baseline = set(prior.get("closure_baseline_ids", [])) if same_window_day else set()
    gained = reviewed - baseline
    closure_since = (prior.get("closure_since", now.isoformat()) if same_window_day
                     and "closure_baseline_ids" in prior and not gained else now.isoformat())
    release_priority = (queue["publication_minimum_met"] and
                        now >= release_cutoff(datetime.fromisoformat(result["planned_publication"])))
    closure_stalled = (not release_priority and 9 <= local.hour <= 22 and queue["actionable_count"] > 0
                       and now-max(datetime.fromisoformat(closure_since), morning)>=timedelta(hours=3))
    result["closure_stalled"] = closure_stalled
    result["closure_since"] = closure_since
    write(state_path,{"draft_sha256":digest,"unchanged_since":since,
                      "window_start":result["window_start"],"observation_date":local.date().isoformat(),
                      "closure_baseline_ids":sorted(baseline | reviewed), "closure_since":closure_since,
                      "closure_stalled":closure_stalled, "stalled":stalled})
    return stalled

def classify_rejections(inbox, prior, result):
    """Report each new/changed rejected packet as a real failure once.

    Keep all currently rejected packets visible, never approve them; an
    immutable prior rejection must not fail every future run indefinitely.
    """
    same_window = all(prior.get(k) == result.get(k) for k in ("window_start", "window_end"))
    previous = prior.get("checkpoint_inbox", {}).get("rejected", []) if same_window else []
    def key(row):
        return row.get("path"), row.get("sha256"), row.get("error")
    known = {key(row) for row in previous}
    return dict(inbox, new_rejected=[row for row in inbox.get("rejected", []) if key(row) not in known])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",default=".")
    parser.add_argument("--now",help="Explicit ISO timestamp for tests")
    parser.add_argument("--evidence-ref",help="Optional pinned public evidence commit for advisory dispatch")
    args=parser.parse_args()
    now=datetime.fromisoformat(args.now) if args.now else datetime.now(timezone.utc)
    prior_path=Path(args.root)/"research"/"editorial-work-queue.json"
    prior=read(prior_path) if prior_path.exists() else {}
    result=prepare(args.root,now)
    if result["action"] in ("RESUME", "INITIALIZED"):
        inbox = apply_inbox(args.root, now)
        if inbox["accepted"]:
            initial_action = result["action"]
            result = prepare(args.root, now)
            result["action"] = initial_action
        result["checkpoint_inbox"] = classify_rejections(inbox, prior, result)
    result["stalled"]=observe(args.root,result,now)
    if result["action"] in ("RESUME", "INITIALIZED"):
        write_dispatch(args.root, result, now, evidence_ref=args.evidence_ref)
    write(Path(args.root)/"research"/"editorial-work-queue.json",result)
    write(Path(args.root)/"research"/"editorial-scope.json",scope_snapshot(args.root,result,now))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 2 if (result["stalled"] or result.get("closure_stalled") or result.get("checkpoint_inbox", {}).get("new_rejected")) else 0

if __name__=="__main__":
    raise SystemExit(main())
