"""Compact bounded job dispatch for short scheduled research runs.

The full queue remains authoritative. Dispatch never marks a review complete.
"""
import hashlib
import json
import re
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from editorial_pool_audit import audit as pool_audit
from editorial_ranking import audit as ranking_audit
from source_coverage import audit as source_audit, timestamp

def evidence_hint(bundle, byte_count, entry, queue, now):
    """Advisory bounded-page-set readiness, NEVER editorial closure.

    Only intact, recent matching-scope captures with every configured listing
    and known unresolved URL present qualify. Unknown links and full-window
    eligibility still require editorial inspection.
    """
    scope = {k: queue[k] for k in ("issue_number", "window_start", "window_end")}
    if (not isinstance(bundle, dict) or any(bundle.get(k) != v for k,v in scope.items())
            or bundle.get("source_id") != entry["source_id"]
            or bundle.get("classification") != "UNVERIFIED_PUBLIC_PAGE_EVIDENCE"
            or bundle.get("editorial_review_complete") is not False
            or bundle.get("additional_discovered_links_not_prefetched") != 0):
        return None
    finished = timestamp(bundle.get("prefetch_finished_at"))
    if not finished or not timedelta(0) <= now-finished <= timedelta(hours=24):
        return None
    observations = bundle.get("observations")
    if not isinstance(observations, list) or not observations:
        return None
    captured, listings, ages = set(), set(), []
    for row in observations:
        if (not isinstance(row, dict) or any(row.get(k) != v for k,v in scope.items())
                or row.get("source_id") != entry["source_id"]
                or row.get("status") != "captured"
                or row.get("classification") != "UNVERIFIED_PUBLIC_PAGE_EVIDENCE"
                or not row.get("raw_path") or not row.get("raw_record_sha256")):
            return None
        observed = timestamp(row.get("observed_at"))
        if not observed or not timedelta(0) <= now-observed <= timedelta(hours=24):
            return None
        snapshots = row.get("snapshots")
        if (not isinstance(snapshots, list) or not snapshots
                or any(not isinstance(s, dict) or not s.get("visible_text")
                       or s.get("text_truncated") is not False
                       or s.get("preview_truncated") is not False
                       or s.get("pagination_error") for s in snapshots)):
            return None
        url = row.get("url")
        if not isinstance(url, str):
            return None
        captured.add(url)
        ages.append(observed)
        if row.get("kind") == "listing":
            if (row.get("link_preview_truncated") is not False
                    or any(s.get("pagination_controls") != [] for s in snapshots)):
                return None
            listings.add(url)
    required = entry.get("discovery_urls") or [entry["official_calendar_url"]]
    unresolved = (entry.get("resume_hint") or {}).get("unresolved_relevant_leads") or []
    if not set(required) <= listings or not set(unresolved) <= captured:
        return None
    # A tiny bundle can remain technically intact after the editor has
    # already found it insufficient (for example an undated homepage).
    # A newer capture of only those same URLs is not a new unexamined page
    # set. Keep the source in normal completion rotation, but don't allow
    # that unchanged URL inventory to monopolize the fast-evidence slot.
    prior = entry.get("prior_index_check") or {}
    if entry.get("last_obstacle") and entry.get("resume_hint"):
        examined = set(prior.get("listing_pages") or [])
        examined.update(lead.get("url") for lead in prior.get("leads", [])
                        if isinstance(lead, dict) and lead.get("url"))
        if captured <= examined:
            return None
    return {"bundle_bytes": byte_count, "captured_pages": len(captured),
            "oldest_observed_at": min(ages).isoformat(),
            "note": "Compact captured page set; editorial inspection required. No source or event verified."}


def page_change_hint(bundle, entry, queue, now, limit=6):
    """Compact change-first advisory handoff, even for incomplete source bundles."""
    scope = {k: queue[k] for k in ("issue_number", "window_start", "window_end")}
    if (not isinstance(bundle, dict) or any(bundle.get(k) != v for k, v in scope.items())
            or bundle.get("source_id") != entry["source_id"]
            or bundle.get("classification") != "UNVERIFIED_PUBLIC_PAGE_EVIDENCE"
            or bundle.get("editorial_review_complete") is not False):
        return None
    sid = entry["source_id"]
    prefix = f"research/page-evidence/{scope['issue_number']}-{scope['window_start']}-to-{scope['window_end']}/{sid}/observations/"
    states = ("CHANGED", "NEW", "INCOMPARABLE", "FETCH_FAILED", "UNCHANGED")
    counts = dict.fromkeys(states, 0)
    rows = []
    untracked = 0
    def sha(value):
        return isinstance(value, str) and bool(re.fullmatch(r"[a-f0-9]{64}", value))
    def path_ok(value, expected_prefix):
        return (isinstance(value, str) and value.startswith(expected_prefix)
                and ".." not in value.split("/") and value.endswith(".json"))
    observations = bundle.get("observations")
    if not isinstance(observations, list):
        return None
    for row in observations:
        if not isinstance(row, dict):
            untracked += 1
            continue
        change = row.get("content_change")
        if not isinstance(change, dict):
            untracked += 1
            continue
        state = change.get("state")
        observed = timestamp(row.get("observed_at"))
        if (any(row.get(k) != v for k, v in scope.items()) or row.get("source_id") != sid
                or row.get("classification") != "UNVERIFIED_PUBLIC_PAGE_EVIDENCE"
                or change.get("schema") != "public-page-content-v1" or state not in states
                or not sha(change.get("page_identity"))
                or not sha(row.get("raw_record_sha256")) or not path_ok(row.get("raw_path"), prefix)
                or not isinstance(row.get("url"), str) or not row["url"].startswith("https://")
                or not observed or not timedelta(0) <= now-observed <= timedelta(hours=24)
                or (state in ("CHANGED", "NEW", "UNCHANGED")
                    and (row.get("status") != "captured" or not sha(change.get("content_sha256"))))):
            untracked += 1
            continue
        old = change.get("baseline") or {}
        if state in ("CHANGED", "UNCHANGED"):
            if not isinstance(old, dict):
                untracked += 1
                continue
            old_path = old.get("raw_path")
            old_time = timestamp(old.get("observed_at"))
            if (not sha(old.get("raw_record_sha256")) or not sha(old.get("content_sha256"))
                    or not path_ok(old_path, "research/page-evidence/")
                    or f"/{sid}/observations/" not in old_path
                    or not old_time or not timedelta(0) < observed-old_time <= timedelta(days=21)
                    or (state == "UNCHANGED") != (change["content_sha256"] == old["content_sha256"])):
                untracked += 1
                continue
        counts[state] += 1
        item = {"state": state, "url": row["url"], "kind": row.get("kind"),
                "observed_at": row["observed_at"], "raw_path": row["raw_path"],
                "raw_record_sha256": row["raw_record_sha256"]}
        if state in ("CHANGED", "UNCHANGED"):
            item.update(baseline={k: old.get(k) for k in ("raw_path", "raw_record_sha256", "observed_at", "issue_number")},
                        added_lead_count=change.get("added_lead_count", 0),
                        missing_lead_count=change.get("missing_lead_count", 0))
            for key in ("added_leads", "missing_leads"):
                values = change.get(key)
                item[key] = [v for v in values[:3] if isinstance(v, str) and v.startswith("https://")] if isinstance(values, list) else []
        rows.append(item)
    if not rows:
        return None
    rows.sort(key=lambda row: (states.index(row["state"]), row["kind"] != "listing", row["url"]))
    return {"counts": counts, "untracked_or_stale_pages": untracked,
            "pages": rows[:limit], "omitted_pages": max(0, len(rows)-limit),
            "note": "Review new/changed/missing leads first using original saved evidence. Unchanged observed content is not verified event availability or full-window coverage; retain all mandatory pages and unresolved leads. Never drop an event from a missing lead alone."}


def read_evidence_bundles(root, queue, ref):
    """Read only matching-window bundles from the pinned fetched evidence commit."""
    if not ref or not re.fullmatch(r"[0-9a-f]{40}", ref):
        return {}
    base = "research/page-evidence/" + queue["issue_number"] + "-" + queue["window_start"] + "-to-" + queue["window_end"]
    bundles = {}
    for entry in queue["pending_sources"]:
        sid = entry["source_id"]
        if not re.fullmatch(r"[\w-]+", sid):
            continue
        result = subprocess.run(["git", "-C", str(root), "show", ref + ":" + base + "/" + sid + "/bundle.json"],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
        if result.returncode:
            continue
        try:
            bundles[sid] = (json.loads(result.stdout), len(result.stdout))
        except (ValueError, UnicodeError):
            continue
    return bundles


def release_cutoff(release):
    return (release.astimezone(ZoneInfo("Europe/Stockholm")) - timedelta(days=1)).replace(hour=18, minute=0, second=0, microsecond=0)


def prior_event_hints(current, draft, now):
    """Reuse the previous published edition as a bounded discovery index.

    Inspired by event-discovery's persistent seen-event store, but never
    discard recurring performances or carry forward verification or scores.
    """
    if (current.get("issue_number") == draft.get("issue_number")
            or current.get("release_mode") != "production"
            or current.get("draft_status") != "editorially_complete"):
        return {}
    published = timestamp(current.get("published_at"))
    if published is None or published > now:
        return {}
    zone = ZoneInfo("Europe/Stockholm")
    def day(value):
        if not isinstance(value, str):
            return None
        try:
            if len(value) == 10:
                return date.fromisoformat(value)
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return dt.astimezone(zone).date() if dt.utcoffset() is not None else None
        except ValueError:
            return None
    start = max(date.fromisoformat(draft["window_start"]), now.astimezone(zone).date())
    end = date.fromisoformat(draft["window_end"])
    known = {(e.get("source_id"), e.get("url")) for e in
             current.get("research_coverage", {}).get("eligible_verified_events", [])
             if e.get("verification_status") == "verified_eligible"}
    result, seen = {}, set()
    for section in ("top3", "new_discoveries", "worth_reconsidering", "calendar_only_events"):
        for event in current.get(section, []):
            sid, url = event.get("source_id"), event.get("url")
            if (not sid or not isinstance(url, str) or not url.startswith("https://")
                    or (sid, url) not in known or (sid, url) in seen):
                continue
            review = event.get("final_review") or {}
            checked = timestamp(review.get("checked_at"))
            if (review.get("organizer_source_url") != url or review.get("event_status") != "scheduled"
                    or checked is None or checked > now):
                continue
            spans = [(day(event.get("visit_start")), day(event.get("visit_end")))]
            if event.get("sessions"):
                spans += [(day(x.get("event_start")), day(x.get("session_end") or x.get("event_end") or x.get("event_start")))
                          for x in event["sessions"] if isinstance(x, dict)]
            else:
                spans.append((day(event.get("event_start")), day(event.get("session_end") or event.get("event_end") or event.get("event_start"))))
            if not any(a and b and a <= b and a <= end and b >= start for a,b in spans):
                continue
            seen.add((sid, url))
            rows = result.setdefault(sid, [])
            identity = event_fact_identity(event)
            rows.append({"url":url, "title":str(event.get("title",""))[:160],
                         "prior_issue":current["issue_number"], "previous_section":section,
                         "historical_checked_at":review["checked_at"],
                         **({"event_identity": identity["event_identity"],
                             "historical_event_fact_sha256": identity["event_fact_sha256"]}
                            if identity else {}),
                         "verification":"HISTORICAL_HINT_RECHECK_REQUIRED"})
    return result


def event_fact_identity(event):
    """Stable organizer URL identity plus exact occurrence IDs and fact digest.

    Advisory only: never replace canonical exact URLs or automatically merge
    cross-source aliases. Include visible fact fields, not verification timestamps
    or image metadata. A changed schedule is a change, not a new unrelated event.
    """
    sid, url = event.get("source_id"), event.get("url")
    if not isinstance(sid, str) or not sid or not isinstance(url, str) or not url.startswith("https://"):
        return None
    def digest(value):
        return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                            separators=(",", ":")).encode("utf-8")).hexdigest()
    identity = digest(["event-url-v1", sid, url])
    def instant(value):
        t = timestamp(value)
        return t.astimezone(ZoneInfo("UTC")).isoformat() if t else None
    def day(value):
        try:
            return date.fromisoformat(value).isoformat()
        except (ValueError, TypeError):
            return None
    sessions = event.get("sessions") or []
    starts = [instant(row.get("event_start")) for row in sessions if isinstance(row, dict)]
    if sessions and (len(starts) != len(sessions) or not all(starts)):
        return None
    if not sessions and event.get("event_start"):
        starts = [instant(event["event_start"])]
        if not all(starts):
            return None
    if starts:
        occurrences = [digest([identity, "session", start]) for start in sorted(set(starts))]
    elif day(event.get("visit_start")) and day(event.get("visit_end")):
        occurrences = [digest([identity, "visit", day(event["visit_start"]), day(event["visit_end"])])]
    else:
        return None
    fields = ("title", "description", "venue", "dates", "price", "booking", "event_status",
              "event_start", "event_end", "session_end", "sessions", "visit_start", "visit_end",
              "exhibition_close_date", "calendar_mode", "calendar_note", "schedule_note", "experience_type")
    facts = {key: event.get(key) for key in fields}
    review = event.get("final_review") or {}
    facts["review_status"] = {key: review.get(key) for key in ("event_status", "booking_status", "notes")}
    return {"event_identity": identity, "occurrence_ids": occurrences,
            "event_fact_sha256": digest(["event-facts-v1", facts])}


def compact_editorial_work(draft, ranking, *, batch_size=8):

    """Bounded advisory ranking/alias work; never mutates the canonical pool."""
    events = [event for section in ("top3", "new_discoveries", "worth_reconsidering", "calendar_only_events")
              for event in draft.get(section, []) if isinstance(event, dict) and event.get("url")]
    missing = set(ranking.get("missing_urls", []))
    ledger = draft.get("editorial_ranking") or {}
    ranked_rows = ledger.get("rows", {}) if isinstance(ledger, dict) else {}
    if not isinstance(ranked_rows, dict):
        ranked_rows = {}
    identities = {event["url"]: event_fact_identity(event) for event in events}
    # Hash-bound rows can be reused only while their facts match. Legacy
    # rows remain compatible; this is advisory and does not change release gates.
    changed = {url for url, row in ranked_rows.items()
               if isinstance(row, dict) and row.get("event_fact_sha256")
               and identities.get(url) and row["event_fact_sha256"] != identities[url]["event_fact_sha256"]}
    missing |= changed
    compact = []
    groups = {}
    norm = lambda value: " ".join(str(value or "").casefold().split())
    for event in events:
        url = event["url"]
        if url in missing and len(compact) < batch_size:
            compact.append(dict({"url": url}, **{key: str(event.get(key) or "")[:limit] for key, limit in
                            (("title", 160), ("description", 320), ("venue", 160),
                             ("dates", 180), ("price", 120), ("booking", 120))}))
            identity = identities[url]
            if identity:
                occurrence_ids = identity["occurrence_ids"]
                compact[-1].update(event_identity=identity["event_identity"],
                                   event_fact_sha256=identity["event_fact_sha256"],
                                   occurrence_count=len(occurrence_ids),
                                   occurrence_ids=occurrence_ids[:8])
            compact[-1]["work_reason"] = "MATERIAL_FACTS_CHANGED" if url in changed else "UNRANKED"
            missing.remove(url)
        title, venue = norm(event.get("title")), norm(event.get("venue"))
        if not title or not venue:
            continue
        def exact_time(value):
            t = timestamp(value)
            return t.astimezone(ZoneInfo("UTC")).isoformat() if t else None
        sessions = event.get("sessions") or []
        if sessions:
            starts = tuple(sorted(set(exact_time(row.get("event_start")) or ""
                                      for row in sessions if isinstance(row, dict))))
            timing = ("sessions", starts) if starts and all(starts) else None
        elif event.get("event_start"):
            start = exact_time(event["event_start"])
            timing = ("sessions", (start,)) if start else None
        elif event.get("visit_start") and event.get("visit_end"):
            timing = ("visit_range", event["visit_start"], event["visit_end"])
        else:
            timing = None
        if timing:
            groups.setdefault((title, venue, timing), []).append(url)
    aliases = [list(dict.fromkeys(urls)) for urls in groups.values()]
    aliases = [urls for urls in aliases if len(urls) > 1]
    return {"ranking_batch": compact, "possible_alias_groups": aliases[:batch_size],
            "remaining_unranked": len(missing), "changed_ranked_count": len(changed), "remaining_alias_groups": max(0, len(aliases)-batch_size),
            "note": "Advisory only: score verified missing rows in a single batch; inspect aliases, preserve distinct sessions and evidence. No automatic merging."}


def make_dispatch(result, draft, raw, current, registry, now, *, root=None, evidence_bundles=None):
    q = result["queue"]
    release = datetime.fromisoformat(result["planned_publication"])
    end = (release + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    progress = draft.get("review_progress", {}).get("index_checks", {})
    receipts = draft.get("research_coverage", {}).get("checkpoint_receipts", {})
    pending = q["pending_sources"]
    by_id = {src["id"]: src for src in registry["sources"]}
    # A worker may have time for only one job. Do not make it visit every
    # untouched source before closing partials. Reserve completion capacity,
    # rotate the first lane after durable receipts and keep distinct sources.
    touched = {}
    for r in receipts.values():
        sid = r["source_id"]
        touched[sid] = touched.get(sid, 0) + 1
    ranked = []
    for fallback in (False, True):
        group = [(i, p) for i, p in enumerate(pending)
                 if (p.get("research_tier") == "fallback") == fallback]
        def key(row):
            i, p = row
            return (touched.get(p["source_id"], 0), p.get("attempts", 0), i)
        completion = sorted((x for x in group if x[1].get("priority_lane") == "completion"), key=key)
        discovery = sorted((x for x in group if x[1].get("priority_lane") != "completion"), key=key)
        lanes = (discovery, completion, completion) if len(receipts) % 3 == 2 else (completion, discovery, completion)
        while (completion or discovery) and len(ranked) < 3:
            for lane in lanes:
                if lane and len(ranked) < 3:
                    ranked.append(lane.pop(0))
    # Reserve one of the three bounded dispatch slots for an actually captured,
    # readable pending page set. Below the publication minimum put it first:
    # short runs may never reach the second job. Once the minimum is met,
    # periodically keep the original first lane. Never prioritize fallback.
    ready = {}
    for i, entry in enumerate(pending):
        sid = entry["source_id"]
        bundle = (evidence_bundles or {}).get(sid)
        if bundle and entry.get("research_tier") != "fallback":
            hint = evidence_hint(*bundle, entry, q, now)
            if hint:
                ready[sid] = hint
    if ready:
        selected = min(((i, e) for i,e in enumerate(pending) if e["source_id"] in ready),
                       key=lambda pair: (touched.get(pair[1]["source_id"], 0),
                                         ready[pair[1]["source_id"]]["bundle_bytes"], pair[0]))
        ranked = [pair for pair in ranked if pair[1]["source_id"] != selected[1]["source_id"]]
        slot = 1 if q["publication_minimum_met"] and len(receipts) % 3 == 2 and ranked and ranked[0][1].get("research_tier") != "fallback" else 0
        ranked.insert(slot, selected)
        ranked = ranked[:3]
    # A compact aggregator bundle is still a discovery index, not a short
    # organizer review. Avoid an all-aggregator dispatch while the operational
    # milestone is unmet and a promising core organizer remains pending.
    # This is a scheduling preference only: keep the other discovery jobs and
    # the complete authoritative queue, with no change to closure gates.
    def is_aggregator(entry):
        return by_id[entry["source_id"]].get("source_type") == "aggregator"
    if (ranked and not q["operational_milestone_met"]
            and all(is_aggregator(entry) for _, entry in ranked)):
        organizer_candidates = [
            (i, entry) for i, entry in enumerate(pending)
            if entry.get("research_tier") != "fallback"
            and not is_aggregator(entry)
            and (entry["source_id"] in ready or (
                not entry.get("last_obstacle")
                and not (entry.get("resume_hint") or {}).get("unresolved_relevant_leads")))
        ]
        if organizer_candidates:
            selected = min(organizer_candidates, key=lambda pair: (
                pair[1]["source_id"] not in ready,
                touched.get(pair[1]["source_id"], 0),
                pair[1].get("attempts", 0),
                ready.get(pair[1]["source_id"], {}).get("bundle_bytes", 0),
                len(pair[1].get("discovery_urls") or []),
                pair[0]))
            ranked = [selected] + ranked[:2]
    # A partial source may already contain an individually verified event.
    # Give saved, non-listing detail leads their own bounded editorial slot
    # without changing source closure, event eligibility or freshness gates.
    # Only use accepted matching-scope partials; known unresolved/conflicting
    # leads continue in the ordinary completion lane.
    pool_urls = {e.get("url") for e in draft.get("research_coverage", {}).get("eligible_verified_events", [])
                 if isinstance(e, dict)}
    promotion = {}
    for i, entry in enumerate(pending):
        sid = entry["source_id"]
        old = progress.get(sid, {})
        if (entry.get("research_tier") == "fallback" or is_aggregator(entry)
                or old.get("window_start") != q["window_start"]
                or old.get("window_end") != q["window_end"]
                or (entry.get("last_obstacle") or "").startswith("Source closure deferred: ")):
            continue
        partials = []
        for partial in draft.get("research_coverage", {}).get("partial_reviews", []):
            path = partial.get("checkpoint_id")
            receipt = receipts.get(path, {})
            observed = timestamp(partial.get("checked_at"))
            if (partial.get("source_id") == sid and receipt.get("source_id") == sid
                    and receipt.get("sha256") and observed
                    and timedelta(0) <= now-observed <= timedelta(hours=72)):
                partials.append((observed, path, partial))
        if not partials:
            continue
        _, path, partial = max(partials, key=lambda x: (x[0], x[1]))
        excluded = (pool_urls | set(old.get("listing_pages") or [])
                    | set(entry.get("discovery_urls") or [])
                    | set(old.get("unresolved_relevant_leads") or []))
        candidates = set(partial.get("candidate_urls") or []) - excluded
        leads = []
        for lead in old.get("leads", []):
            if not isinstance(lead, dict):
                continue
            url = lead.get("url")
            observed = timestamp(lead.get("checked_at") or partial.get("checked_at"))
            if (url in candidates and isinstance(url, str) and url.startswith("https://")
                    and observed and timedelta(0) <= now-observed <= timedelta(hours=72)
                    and len(lead.get("finding") or "") >= 12):
                leads.append({"url": url, "checked_at": observed.isoformat()})
        if leads:
            promotion[sid] = {"checkpoint_path": path, "checkpoint_sha256": receipts[path]["sha256"],
                              "detail_leads": leads[:3],
                              "note": "Unpromoted saved detail leads; inspect original evidence and verify event eligibility. Not a verified event or source closure."}
    if promotion:
        selected = min(((i, e) for i, e in enumerate(pending) if e["source_id"] in promotion),
                       key=lambda pair: (touched.get(pair[1]["source_id"], 0),
                                         -len(promotion[pair[1]["source_id"]]["detail_leads"]), pair[0]))
        selected_id = selected[1]["source_id"]
        ranked = [pair for pair in ranked if pair[1]["source_id"] != selected_id]
        slot = 0 if len(receipts) % 3 == 0 else min(1, len(ranked))
        if ranked and ranked[0][1].get("research_tier") == "fallback":
            slot = 0
        ranked.insert(slot, selected)
        ranked = ranked[:3]
        promotion = {selected_id: promotion[selected_id]}
    history = prior_event_hints(current, draft, now)
    jobs = []
    for _, entry in ranked:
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
        # Closure-only repair should start from the immutable saved evidence,
        # not repeat a listing read. Only offer this lane while the previous
        # evidence is fresh and no genuine listing/detail work is outstanding.
        repair = None
        obstacle = entry.get("last_obstacle") or ""
        # A no-scan partial with all configured pages accounted for can also
        # be ready for editorial closure assessment (e.g. a no-fit calendar).
        # Never infer exhaustion, eligibility or completion from this hint.
        if hints and hints.get("unresolved_relevant_leads") == [] and not unexamined:
            matches = []
            for path, receipt in receipts.items():
                observed = timestamp(receipt.get("checked_at"))
                if (receipt.get("source_id") == sid and receipt.get("sha256")
                    and observed and timedelta(0) <= now-observed <= timedelta(hours=72)):
                    matches.append((observed, path, receipt))
            if matches:
                _, path, receipt = max(matches, key=lambda x: (x[0], x[1]))
                error = receipt.get("closure_error")
                if error and obstacle == "Source closure deferred: " + error:
                    repair = {"path": path, "sha256": receipt["sha256"],
                              "error": error, "checked_at": receipt["checked_at"]}
                elif (receipt.get("full_review_submitted") is False
                      and receipt.get("full_review_accepted") is False
                      and not receipt.get("closure_error")):
                    repair = {"path": path, "sha256": receipt["sha256"],
                              "error": "source_scan not submitted; assess saved evidence for genuine full-window closure",
                              "checked_at": receipt["checked_at"],
                              "assessment_only": True}
        captured_bundle = (evidence_bundles or {}).get(sid)
        change_hint = page_change_hint(captured_bundle[0], entry, q, now) if captured_bundle and not repair else None
        promotion_hint = promotion.get(sid) if not repair else None
        if promotion_hint:
            candidate = promotion_hint["detail_leads"][0]["url"]
        jobs.append({"source_id":sid, "official_url":entry["official_calendar_url"],
                     "job_type":"repair_saved_closure" if repair else "research",
                     "repair_packet":repair,
                     "first_page_url":None if repair else candidate, "discovery_urls":entry.get("discovery_urls", []),
                     "saved_lead":known.get(candidate), "saved_checked_at":old.get("checked_at"),
                     "public_evidence_hint":ready.get(sid),
                     "page_change_hint":change_hint,
                     "event_promotion_hint":promotion_hint,
                     "prior_event_hints":[h for h in history.get(sid, []) if h["url"] not in pool_urls and h["url"] not in known][:3] if not repair else [],
                     "unexamined_discovery_urls":unexamined,
                     "last_obstacle":entry.get("last_obstacle"),
                     "priority_lane":entry.get("priority_lane", "discovery"),
                     "editorial_instructions":by_id[sid].get("editorial_instructions",""),
                     "unresolved_count":len(unresolved), "remaining_urls":unresolved,
                     "next_action":(("Read repair_packet and saved original observations first. Confirm full-window listing/pagination exhaustion and reconcile all relevant leads/events; if genuinely complete submit source_scan with original evidence timestamps in a new immutable packet. Otherwise resolve the specific remaining gap; no inferred completion."
                                     if repair.get("assessment_only") else
                                     "Read repair_packet first. Correct only the named closure gap using actual saved evidence and original timestamps. Retrieve pages only for missing or stale facts; write a new immutable correction, never edit the original.")
                                    if repair else ("Read the saved checkpoint and matching bundle; verify individual saved detail leads, write eligible event objects immediately even if the source remains partial, and then continue closure or the next distinct job." if promotion_hint else "Open first_page_url and persist actual new evidence before more research. Include independently verified eligible events in the first checkpoint even if source closure remains pending.")),
                     "packet_directory":f"research/checkpoints/{q['issue_number']}-{q['window_start']}-to-{q['window_end']}/{sid}/"})
    planning = source_audit(dict(draft, published_at=now.isoformat()), registry, strict=True, as_of=now)
    pool = pool_audit(draft, root=root)
    ranking = ranking_audit(draft)
    # Saturday 18:00 in the publication timezone is a hard dispatch switch,
    # not a change to any evidence or release gate. Keep pending sources in
    # the authoritative queue; do not offer discovery as the next action.
    cutoff = release_cutoff(release)
    release_priority = now >= cutoff and planning["ready_for_source_coverage"]
    if release_priority:
        jobs = []
    return {"issue_number":q["issue_number"],"window_start":q["window_start"],"window_end":q["window_end"],
            "action":result["action"],"planned_publication":result["planned_publication"],
            "active_until":result.get("active_until", end.isoformat()),"late_recovery":result.get("late_recovery", False),"generated_at":now.isoformat(),
            "draft_blob_sha":hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest(),
            "current_window_start":current.get("window_start"),"current_window_end":current.get("window_end"),
            "reviewed_count":planning["reviewed_count"],"registered_count":planning["registered_count"],
            "fresh_reviewed_count":planning.get("fresh_reviewed_count", planning["reviewed_count"]),
            "freshness_recheck_ids":planning.get("freshness_recheck_ids", []),
            "pending_count":q["pending_count"],"actionable_count":q["actionable_count"],
            "historical_registry_count":q.get("historical_registry_count", q["registry_count"]),
            "policy_deferred_sources":q.get("policy_deferred_sources", []),"jobs":jobs,
            "publication_minimum_met":planning["ready_for_source_coverage"],
            "minimum_reviewed_count":q["minimum_reviewed_count"],
            "operational_review_milestone":q["operational_review_milestone"],
            "operational_milestone_met":q["operational_milestone_met"],
            "reviews_to_milestone":q["reviews_to_milestone"],
            "research_stage":q["stage"],
            "execution_mode":"RELEASE_READINESS" if release_priority else "RESEARCH",
            "release_priority_from":cutoff.isoformat(),
            "target_reviewed_count":q["target_reviewed_count"],
            "pool_audit_ok":pool["ok"],"pool_audit_errors":pool["errors"],
            "eligible_event_urls":sorted(url for url in pool_urls if isinstance(url, str)),
            "ranking":{"ranked_count":ranking["ranked_count"],"pool_count":ranking["pool_count"],"ok":ranking["ok"]},
            "compact_editorial_work":compact_editorial_work(draft, ranking) if planning["ready_for_source_coverage"] and pool["ok"] else None,
            "dispatch_policy":"Core before fallback; reserve one slot for a recent intact bounded public evidence set when available; prefer untouched evidence, put ready evidence first below the publication minimum (subject to event-promotion rotation), skip already examined URL sets with saved obstacles, retain completion/discovery rotation. Below the milestone, prevent all-aggregator dispatch when a promising core organizer remains pending. Reserve a bounded event-promotion slot for accepted unpromoted organizer detail leads; preserve other closure/discovery slots. This is planning only.",
            "note":"One durable page-set checkpoint is the first milestone, not a run cap. Continue if possible. No publication authorization."}

def write_dispatch(root, result, now, *, evidence_ref=None):
    root=Path(root)
    raw=(root/"issues/next-draft.json").read_bytes()
    load=lambda path:json.loads((root/path).read_text(encoding="utf-8"))
    bundles=read_evidence_bundles(root, result["queue"], evidence_ref)
    dispatch=make_dispatch(result,json.loads(raw),raw,load("issues/current.json"),load("discovery_sources.json"),now,root=root,evidence_bundles=bundles)
    (root/"research/editorial-dispatch.json").write_text(json.dumps(dispatch,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
