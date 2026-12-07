#!/usr/bin/env python3
"""Verify the sealed candidate before publishing an already-delivered issue.

No render, network organizer recheck, private receipt data or email here.
Private delivery authorization and receipt verification happen before publication.
"""
import argparse
import json
import re
from pathlib import Path
from release_authorization import verify_release, artifact_errors


def verify(current, candidate, manifest, history, *, html, client_qa, visual_qa, artifact_commit_sha):
    errors = verify_release(manifest, candidate, channel="production")
    errors += artifact_errors(manifest, html=html, client_qa=client_qa, visual_qa=visual_qa)
    if current != candidate:
        errors.append("Published issue differs from the exact sealed candidate")
    if (candidate.get("release_mode") != "production" or candidate.get("rehearsal") is not False
            or candidate.get("visual_test") is not False):
        errors.append("Explicit production candidate required")
    source = manifest.get("source_commit_sha", "")
    digest = manifest.get("html_sha256", "")
    if not isinstance(source, str) or not re.fullmatch(r"[a-f0-9]{40}", source):
        errors.append("Missing exact candidate source commit")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        errors.append("Missing exact candidate HTML digest")
    keys = ("issue_number", "window_start", "window_end")
    rows = [r for r in history.get("records", [])
            if all(r.get(k) == candidate.get(k) for k in keys)]
    if not all(candidate.get(k) for k in keys) or len(rows) != 1 or not (
            rows[0].get("delivery_verified") is True
            and rows[0].get("source_commit_sha") == source
            and rows[0].get("html_sha256") == digest
            and isinstance(artifact_commit_sha, str)
            and re.fullmatch(r"[a-f0-9]{40}", artifact_commit_sha)
            and rows[0].get("artifact_commit_sha") == artifact_commit_sha):
        errors.append("Exact verified production delivery history required; never resend for publication")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issue", required=True)
    parser.add_argument("--directory", required=True)
    parser.add_argument("--history", required=True)
    parser.add_argument("--artifact-commit-sha", required=True)
    args = parser.parse_args()
    directory = Path(args.directory)
    load = lambda path: json.loads(Path(path).read_text(encoding="utf-8"))
    try:
        errors = verify(load(args.issue), load(directory / "issue.json"),
                        load(directory / "delivery-manifest.json"), load(args.history),
                        html=(directory / "outgoing.html").read_text(encoding="utf-8"),
                        client_qa=load(directory / "client-qa.json"),
                        visual_qa=load(directory / "visual-qa.json"),
                        artifact_commit_sha=args.artifact_commit_sha)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        errors = ["Sealed candidate or verified delivery history unavailable"]
    print(json.dumps({"ready_for_publication": not errors, "errors": errors,
                      "sends_email": False}, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
