#!/usr/bin/env python3
"""Separate regression checks from an intentional production validation.

Code/policy changes must be tested without treating the old published edition as
new. Actual current.json changes and explicit validation requests retain every
existing strict gate. This module never sends mail or edits issue data.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path


ISSUE_PATH = 'issues/current.json'


def issue_blob(ref):
    if not re.fullmatch(r'[0-9a-f]{40,64}', ref or ''):
        raise ValueError('Expected an immutable commit SHA')
    commit = subprocess.run(['git', 'rev-parse', '--verify', ref + '^{commit}'],
                            capture_output=True, text=True)
    if commit.returncode:
        raise ValueError('Cannot inspect the requested commit; fetch its history first')
    blob = subprocess.run(['git', 'rev-parse', '--verify', ref + ':' + ISSUE_PATH],
                          capture_output=True, text=True)
    return blob.stdout.strip() if blob.returncode == 0 else None


def issue_changed(before, after):
    current = issue_blob(after)
    previous = None if before and set(before) == {'0'} else issue_blob(before)
    return current != previous


def assess(event, *, current_changed=False, validate_current=False):
    if event not in ('push', 'workflow_dispatch', 'pull_request'):
        raise ValueError('Unsupported release event')
    requested = (event == 'push' and current_changed) or (
        event == 'workflow_dispatch' and validate_current)
    return {
        'validate_current_issue': requested,
        'mode': 'strict_production_validation' if requested else 'regression_checks_only',
        'reason': ('Published issue changed; run all strict release safeguards' if event == 'push' and requested
                   else 'Explicit validation requested; run all strict release safeguards' if requested
                   else 'Published issue unchanged; test code without revalidating an old edition'),
        'sends_email': False,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--event', required=True)
    p.add_argument('--before')
    p.add_argument('--after')
    p.add_argument('--validate-current', choices=('true', 'false'), default='false')
    p.add_argument('--output')
    a = p.parse_args()
    result = assess(a.event,
                    current_changed=issue_changed(a.before, a.after) if a.event == 'push' else False,
                    validate_current=a.validate_current == 'true')
    if a.output:
        dest = Path(a.output)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
