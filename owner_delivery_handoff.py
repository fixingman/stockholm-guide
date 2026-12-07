#!/usr/bin/env python3
"""Private, no-send checkpoint for a scheduled owner-only delivery.

Read actual Gmail duplicate-check/Inbox evidence on stdin; never put it in CI.
The caller still owns Gmail I/O. Exit zero may mean ALREADY_VERIFIED: always
read authorized/action, and never turn a retry into an automatic resend.
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from editorial_quality import verified_timestamp
from final_freshness import audit_freshness
from release_authorization import (artifact_errors, clean_address, verify_release,
                                   verify_test_delivery)


def assess(manifest, issue, *, html, client_qa, visual_qa,
           expected_source_sha, private, now=None):
    now = now or datetime.now(timezone.utc)
    # The explicit production-staging path still authorizes ONLY an owner test.
    staging = private.get('production_staging') is True
    channel = 'production' if staging else 'smoke'
    errors = verify_release(manifest, issue, channel=channel)
    errors += artifact_errors(manifest, html=html, client_qa=client_qa, visual_qa=visual_qa)
    if not expected_source_sha or manifest.get('source_commit_sha') != expected_source_sha:
        errors.append('Validated artifacts do not match the requested immutable source commit')
    if staging:
        if (issue.get('release_mode') != 'production' or issue.get('rehearsal') is not False
                or issue.get('visual_test') is not False):
            errors.append('Production staging requires the sealed non-rehearsal candidate')
    elif issue.get('release_mode') != 'owner_only':
        errors.append('Owner handoff requires an explicitly owner_only issue')
    owner = clean_address(private.get('owner', ''))
    if not owner:
        errors.append('Missing verified owner mailbox')
    if errors:
        return {'authorized': False, 'action': 'BLOCKED', 'errors': errors}

    receipt = private.get('receipt')
    if receipt is not None:
        if receipt.get('source_commit_sha') != expected_source_sha or receipt.get('html_sha256') != manifest.get('html_sha256'):
            errors.append('Existing receipt belongs to different source or HTML; verify Gmail before proceeding')
        errors += verify_test_delivery(manifest, owner=owner, to=receipt.get('to', []),
                                      cc=receipt.get('cc', []), bcc=receipt.get('bcc', []),
                                      message_id=receipt.get('message_id'),
                                      received_html_sha256=receipt.get('received_html_sha256'),
                                      received=receipt.get('received') is True,
                                      subject=receipt.get('subject', ''))
        if receipt.get('inbox_label_verified') is not True:
            errors.append('Private receipt must confirm the actual Inbox label')
        return {'authorized': False, 'action': 'BLOCKED' if errors else 'ALREADY_VERIFIED',
                'errors': errors, 'send_again': False}

    if staging:
        approval = private.get('staging_authorization') or {}
        if (approval.get('explicit_owner_approval') is not True
                or approval.get('issue_number') != issue.get('issue_number')
                or approval.get('window_start') != issue.get('window_start')
                or approval.get('window_end') != issue.get('window_end')
                or not issue.get('window_start') or not issue.get('window_end')
                or approval.get('source_commit_sha') != expected_source_sha
                or approval.get('html_sha256') != manifest.get('html_sha256')
                or not isinstance(private.get('subject'), str)
                or not private['subject'].startswith('[TEST]')
                or approval.get('subject') != private.get('subject')):
            errors.append('Exact explicit approval required for production staging')
    duplicate = private.get('duplicate_check') or {}
    checked = verified_timestamp(duplicate.get('checked_at'))
    if not checked or not timedelta(0) <= now - checked <= timedelta(minutes=10):
        errors.append('Missing fresh real Gmail duplicate search (within 10 minutes)')
    if duplicate.get('issue_number') != issue.get('issue_number') or clean_address(duplicate.get('owner', '')) != owner:
        errors.append('Duplicate search must cover this exact issue and owner mailbox')
    count = duplicate.get('matching_issue_sent_count')
    if type(count) is not int or count < 0:
        errors.append('Duplicate search must report the actual matching Sent count')
    elif count:
        # Only a separately authorized owner revision may follow earlier tests.
        # All matching prior messages must have verified owner Inbox receipts.
        revision = private.get('revision_authorization') or {}
        prior = duplicate.get('prior_verified_receipts') or []
        digest = manifest.get('html_sha256')
        if (revision.get('explicit_owner_approval') is not True
                or revision.get('issue_number') != issue.get('issue_number')
                or revision.get('source_commit_sha') != expected_source_sha
                or revision.get('html_sha256') != digest
                or revision.get('window_start') != issue.get('window_start')
                or revision.get('window_end') != issue.get('window_end')
                or not issue.get('window_start') or not issue.get('window_end')
                or type(revision.get('revision_number')) is not int
                or revision.get('revision_number') != count + 1
                or private.get('subject') != revision.get('subject')
                or not isinstance(private.get('subject'), str)
                or not private['subject'].startswith('[TEST]')
                or f"revision {count + 1}" not in private['subject'].lower()):
            errors.append('Existing owner test: require explicit authorization for exact new revision')
        if not isinstance(prior, list) or len(prior) != count:
            errors.append('Every matching prior message requires a verified receipt')
        else:
            ids = set()
            for old in prior:
                old_digest = old.get('html_sha256')
                if (old.get('issue_number') != issue.get('issue_number')
                        or old.get('inbox_label_verified') is not True
                        or not isinstance(old_digest, str) or len(old_digest) != 64
                        or any(ch not in '0123456789abcdef' for ch in old_digest)
                        or old_digest == digest
                        or not old.get('source_commit_sha')
                        or old.get('source_commit_sha') == expected_source_sha
                        or old.get('message_id') in ids):
                    errors.append('Prior test is unverified, duplicated or matches this revision')
                ids.add(old.get('message_id'))
                errors += verify_test_delivery({'html_sha256': old_digest}, owner=owner,
                    to=old.get('to', []), cc=old.get('cc', []), bcc=old.get('bcc', []),
                    message_id=old.get('message_id'), received_html_sha256=old.get('received_html_sha256'),
                    received=old.get('received') is True, subject=old.get('subject', ''))
    elif private.get('revision_authorization'):
        errors.append('Revision authorization requires the actual earlier matching tests')
    if [clean_address(x) for x in private.get('to', [])] != [owner] or private.get('cc') or private.get('bcc'):
        errors.append('Test must have exactly the owner in To and no CC/BCC')
    errors += audit_freshness(issue, now=now)['errors']
    return {'authorized': not errors, 'action': 'BLOCKED' if errors else 'SEND_OWNER_ONCE',
            'errors': errors, 'subscriber_delivery_authorized': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('manifest', 'issue', 'html', 'client-qa', 'visual-qa', 'expected-source-sha'):
        p.add_argument('--' + arg, required=True)
    a = p.parse_args()
    try:
        load = lambda path: json.loads(Path(path).read_text())
        result = assess(load(a.manifest), load(a.issue), html=Path(a.html).read_text(),
                        client_qa=load(a.client_qa), visual_qa=load(a.visual_qa),
                        expected_source_sha=a.expected_source_sha, private=json.load(sys.stdin))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        result = {'authorized': False, 'action': 'BLOCKED',
                  'errors': ['Invalid or unavailable private owner-handoff evidence']}
    print(json.dumps(result, indent=2))
    return 0 if result['action'] in ('SEND_OWNER_ONCE', 'ALREADY_VERIFIED') else 1


if __name__ == '__main__':
    raise SystemExit(main())
