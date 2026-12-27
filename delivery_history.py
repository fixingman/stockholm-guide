#!/usr/bin/env python3
"""No-send post-delivery history. Private evidence arrives only on stdin."""
import argparse
import copy
import json
import re
import sys
from pathlib import Path
from editorial_quality import hostname
from release_authorization import clean_address, verify_release, verify_test_delivery

def project(issue, manifest, private):
    """Emit only allowlisted public metadata after an actual verified receipt."""
    channel = manifest.get("release_channel")
    if channel not in ("smoke", "production"):
        raise ValueError("Invalid channel")
    errors = verify_release(manifest, issue, channel=channel)
    staging = channel == "production" and private.get("production_staging") is True
    if staging and (issue.get("release_mode") != "production" or issue.get("rehearsal") is not False or issue.get("visual_test") is not False):
        errors.append("Production staging requires a sealed non-rehearsal candidate")
    receipt = private.get("receipt") or {}
    owner = clean_address(private.get("owner", ""))
    source, digest = manifest.get("source_commit_sha"), manifest.get("html_sha256")
    if not isinstance(source, str) or not re.fullmatch(r"[a-f0-9]{40}", source):
        errors.append("Invalid source SHA")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        errors.append("Invalid HTML digest")
    if receipt.get("source_commit_sha") != source or receipt.get("html_sha256") != digest:
        errors.append("Receipt belongs to another release")
    if receipt.get("issue_number") != issue.get("issue_number"):
        errors.append("Receipt issue mismatch")
    if not owner:
        errors.append("Missing verified owner")
    if channel == "smoke" or staging:
        errors += verify_test_delivery(manifest, owner=owner, to=receipt.get("to", []),
            cc=receipt.get("cc", []), bcc=receipt.get("bcc", []),
            message_id=receipt.get("message_id"), received_html_sha256=receipt.get("received_html_sha256"),
            received=receipt.get("received") is True, subject=receipt.get("subject", ""))
        if receipt.get("inbox_label_verified") is not True:
            errors.append("Inbox label not verified")
    else:
        approved = private.get("approved_bcc") or []
        actual = receipt.get("bcc") or []
        norm = lambda rows: [clean_address(a) for a in rows]
        if (private.get("production_authorized") is not True
                or receipt.get("sent_label_verified") is not True
                or not receipt.get("message_id")
                or receipt.get("sent_html_sha256") != digest
                or not receipt.get("subject") or receipt["subject"].startswith("[TEST]")
                or norm(receipt.get("to", [])) != [owner] or receipt.get("cc")
                or not approved or not all(norm(approved))
                or len(set(norm(approved))) != len(approved)
                or len(actual) != len(approved) or sorted(norm(actual)) != sorted(norm(approved))):
            errors.append("Verified production Sent MIME and authorized recipient match required")
    top = issue.get("top3", [])
    if len(top) != 3 or len({e.get("url") for e in top}) != 3 or any(
            not e.get("title") or not hostname(e.get("url")) for e in top):
        errors.append("Three distinct exact featured events required")
    if not issue.get("window_start") or not issue.get("window_end"):
        errors.append("Issue window missing")
    artifact_commit = receipt.get("artifact_commit_sha")
    issue_number = str(issue.get("issue_number", ""))
    pin_required = channel == "production" and issue_number.isdigit() and int(issue_number) >= 8
    if pin_required or artifact_commit is not None:
        if not isinstance(artifact_commit, str) or not re.fullmatch(r"[a-f0-9]{40}", artifact_commit):
            errors.append("Exact published candidate artifact commit is required")
    if errors:
        raise ValueError("; ".join(errors))
    record = {"issue_number": issue["issue_number"], "window_start": issue["window_start"],
              "window_end": issue["window_end"], "source_commit_sha": source,
              "html_sha256": digest, "delivery_verified": True}
    if channel == "production" and artifact_commit:
        record["artifact_commit_sha"] = artifact_commit
    if staging:
        # A staging receipt is neither smoke coverage nor production delivery.
        # Do not promote featured history before the actual subscriber send.
        return {"channel": "production-staging", "record": record, "featured": []}
    kind = "owner-only-test" if channel == "smoke" else "production-sent"
    featured = [{"title": e["title"], "url": e["url"], "issue": issue["issue_number"],
                 "kind": kind, "window_start": issue["window_start"], "window_end": issue["window_end"],
                 "source_commit_sha": source} for e in top]
    return {"channel": channel, "record": record, "featured": featured}

def merge(projection, owner_history, featured_history, production_history=None):
    """Replay-safe merge; no recipient, message ID, private receipt or MIME retained."""
    owner_history, featured_history = copy.deepcopy(owner_history), copy.deepcopy(featured_history)
    production_history = copy.deepcopy(production_history or {"schema_version":1,"records":[]})
    staging = projection["channel"] == "production-staging"
    target = owner_history if projection["channel"] == "smoke" or staging else production_history
    r = projection["record"]
    records = target.setdefault("production_staging_records" if staging else "records", [])
    key = lambda row: (row["issue_number"], row["window_start"], row["window_end"], row["html_sha256"])
    if projection["channel"] == "production" and any(
            key(old)[:3] == key(r)[:3] and key(old) != key(r) for old in records):
        raise ValueError("Conflicting production delivery for same issue/window; investigate, never resend")
    if not any(key(old) == key(r) for old in records):
        records.append(r)
    for field in ("history", "top3"):
        rows = featured_history.setdefault(field, [])
        # Same issue/event across owner revisions is one editorial history entry.
        for item in projection["featured"]:
            if not any(old.get("issue") == item["issue"] and old.get("url") == item["url"]
                       and old.get("kind") == item["kind"] for old in rows):
                rows.append(item)
    return {"owner_history":owner_history,"featured_history":featured_history,"production_history":production_history}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("issue", "manifest", "owner-history", "featured-history", "production-history"):
        p.add_argument("--"+name, required=True)
    a=p.parse_args()
    load=lambda path:json.loads(Path(path).read_text())
    try:
        projection=project(load(a.issue),load(a.manifest),json.load(sys.stdin))
        result=merge(projection,load(a.owner_history),load(a.featured_history),
                     load(a.production_history) if Path(a.production_history).exists() else None)
        print(json.dumps({"ok":True,**result},ensure_ascii=False,indent=2))
    except (ValueError,TypeError,KeyError,AttributeError,OSError) as exc:
        # Never echo private data or receipt contents.
        print(json.dumps({"ok":False,"error":"History evidence invalid or conflicting; inspect privately"}))
        return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())
