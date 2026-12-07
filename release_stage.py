#!/usr/bin/env python3
"""Public no-send orchestration. Editorial judgments and private mail stay outside CI."""
import argparse
import hashlib
import json
import os
import zipfile
from pathlib import Path
from editorial_quality import audit as editorial_audit
from editorial_ranking import audit as ranking_audit
from final_freshness import audit_freshness
from release_authorization import artifact_errors, verify_release

RUNTIME = ("owner_delivery_handoff.py", "release_authorization.py",
           "payload_integrity.py", "final_freshness.py", "editorial_quality.py", "delivery_history.py",
           "recipient_guard.py")


def scope_status(draft, current, *, now=None):
    """Do not perform image/network validation for obsolete or inactive drafts."""
    from datetime import datetime, timezone
    from edition_lifecycle import window
    now = now or datetime.now(timezone.utc)
    start, end, _, active = window(now)
    scope = (draft.get("window_start"), draft.get("window_end"))
    target = (start.isoformat(), end.isoformat())
    if not active:
        return "OUTSIDE_WINDOW"
    if (current.get("window_start"), current.get("window_end")) == target:
        return "ALREADY_PUBLISHED"
    if scope != target:
        return "AWAIT_MATCHING_DRAFT"
    return "ACTIVE"


def readiness(draft, queue, preflight, history, *, now=None):
    """Report one next editorial stage and retain concrete repair reasons."""
    editorial = editorial_audit(draft, history=history, strict=True, as_of=now)
    freshness = audit_freshness(draft, now=now)
    pool_ok = preflight["event_pool"]["ok"]
    ranking = ranking_audit(draft)
    ranking_required = str(draft.get("issue_number", "")).isdigit() and int(draft["issue_number"]) >= 8
    minimum = queue["publication_minimum_met"]
    top = draft.get("top3", [])
    images = (len(top) == 3 and all(e.get("image_verified") is True
              and e.get("image_url") and (e.get("image_identity_review") or {}).get("event_match") is True
              for e in top))
    errors = list(dict.fromkeys(preflight["errors"] + editorial["errors"] + freshness["errors"]))
    if not minimum or not pool_ok:
        stage = "RESEARCH"
    elif ranking_required and not ranking["ok"]:
        stage = "RANK"
    elif len(top) != 3 or not images:
        stage = "CURATE"
    elif errors or draft.get("draft_status") != "editorially_complete":
        stage = "FINISH_EDITORIAL"
    else:
        stage = "VALIDATE"
    return {"issue_number": draft.get("issue_number"), "window_start": draft.get("window_start"),
            "window_end": draft.get("window_end"), "release_mode": draft.get("release_mode"),
            "next_action": stage, "image_candidates_ready": bool(images),
            "ready_for_validation": stage == "VALIDATE",
            "source_reviewed": queue["reviewed_count"], "source_target": queue["registry_count"],
            "remaining_source_ids": [e["source_id"] for e in queue["pending_sources"]],
            "repair_errors": errors, "ranking": ranking,
            "ranking_required": ranking_required, "private_send_authorized": False}


def early_images(issue, checker=None):
    """Use exactly the same anonymous, decoded-image check as the final gate."""
    if checker is None:
        from delivery_guard import image_delivery_check
        checker = image_delivery_check
    rows = []
    for item in issue.get("top3", []):
        url = item.get("image_url", "")
        if item.get("image_cache_file"):
            url = "https://fixingman.github.io/stockholm-guide/assets/" + item["image_cache_file"]
        if item.get("image_verified") is not True:
            result = {"url": url, "ok": False, "reason": "missing verified photo"}
        else:
            result = checker(url)
        rows.append({"title": item.get("title"), **result})
    urls = [x.get("url") for x in rows]
    return {"ok": len(rows) == 3 and len(set(urls)) == 3 and all(r.get("ok") is True for r in rows),
            "images": rows, "next_action_on_failure": "REPAIR_FEATURED_IMAGE",
            "private_send_authorized": False}


def seal_bundle(directory, source_sha, root=Path("."), *, channel="smoke"):
    """Bind exact public bytes to their validation commit BEFORE artifact upload."""
    directory, root = Path(directory), Path(root)
    if not source_sha or len(source_sha) != 40 or any(c not in "0123456789abcdef" for c in source_sha):
        raise ValueError("Exact source commit SHA required")
    read = lambda name: json.loads((directory / name).read_text())
    m, issue = read("delivery-manifest.json"), read("issue.json")
    if channel == "smoke":
        if issue.get("release_mode") != "owner_only":
            raise ValueError("Owner-only bundle required")
    elif channel == "production":
        if (issue.get("release_mode") != "production" or issue.get("rehearsal") is not False
                or issue.get("visual_test") is not False):
            raise ValueError("Explicit non-rehearsal production candidate required")
    else:
        raise ValueError("Unknown seal channel")
    m.update(release_channel=channel, source_commit_sha=source_sha)
    if channel == "smoke":
        m["smoke_test_only"] = True
    else:
        m.pop("smoke_test_only", None)
    errors = verify_release(m, issue, channel=channel) + artifact_errors(
        m, html=(directory / "outgoing.html").read_text(),
        client_qa=read("client-qa.json"), visual_qa=read("visual-qa.json"))
    if errors:
        raise ValueError("; ".join(errors))
    (directory / "delivery-manifest.json").write_text(json.dumps(m, indent=2, ensure_ascii=False)+"\n")
    # Runtime travels with the exact artifact; no extra mutable branch lookup.
    runtime = {name: (root / name).read_bytes() for name in RUNTIME}
    with zipfile.ZipFile(directory / "owner-handoff-runtime.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in runtime.items():
            z.writestr(name, data)
        z.writestr("runtime-manifest.json", json.dumps({
            "runtime_commit_sha": source_sha, "sends_email": False,
            "requires_private_stdin": True,
            "file_sha256": {name: hashlib.sha256(data).hexdigest() for name, data in runtime.items()}
        }, indent=2)+"\n")
    names = ("outgoing.html", "delivery-manifest.json", "issue.json",
             "client-qa.json", "visual-qa.json", "owner-handoff-runtime.zip")
    receipt = {"issue_number": issue["issue_number"], "window_start": issue["window_start"],
               "window_end": issue["window_end"], "source_commit_sha": source_sha,
               "html_sha256": m["html_sha256"], "release_channel": channel,
               "next_action": "PRIVATE_DELIVERY_CHECK" if channel == "smoke" else "PRIVATE_PRODUCTION_STAGING",
               "private_send_authorized": False,
               "file_sha256": {n: hashlib.sha256((directory/n).read_bytes()).hexdigest() for n in names}}
    (directory/"bundle-index.json").write_text(json.dumps(receipt, indent=2)+"\n")
    return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    a = sub.add_parser("images")
    a.add_argument("--data", required=True)
    a.add_argument("--report", required=True)
    b = sub.add_parser("seal")
    b.add_argument("--directory", required=True)
    b.add_argument("--source-sha", default=os.environ.get("GITHUB_SHA"))
    b.add_argument("--channel", choices=("smoke", "production"), default="smoke")
    args = p.parse_args()
    if args.action == "images":
        result = early_images(json.loads(Path(args.data).read_text()))
        Path(args.report).write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result["ok"] else 1
    print(json.dumps(seal_bundle(args.directory, args.source_sha, channel=args.channel), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
