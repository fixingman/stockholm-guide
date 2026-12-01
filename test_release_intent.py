"""Real release requests keep strict validation; policy-only commits do not replay old issues."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from release_intent import assess, issue_changed


class ReleaseIntentTests(unittest.TestCase):
    def test_code_change_is_checks_only(self):
        r = assess('push', current_changed=False)
        self.assertFalse(r['validate_current_issue'])
        self.assertEqual(r['mode'], 'regression_checks_only')
        self.assertFalse(r['sends_email'])

    def test_changed_issue_still_requires_full_validation(self):
        self.assertTrue(assess('push', current_changed=True)['validate_current_issue'])

    def test_dispatch_requires_intent_and_never_waives_strict_checks(self):
        self.assertFalse(assess('workflow_dispatch')['validate_current_issue'])
        r = assess('workflow_dispatch', validate_current=True)
        self.assertTrue(r['validate_current_issue'])
        self.assertEqual(r['mode'], 'strict_production_validation')

    def test_pull_request_never_publishes(self):
        self.assertFalse(assess('pull_request', current_changed=True)['validate_current_issue'])

    def test_unknown_event_fails_closed(self):
        with self.assertRaises(ValueError):
            assess('schedule')

    def test_actual_git_history_distinguishes_policy_and_issue_changes(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*args):
                return subprocess.check_output(['git', '-C', d, *args], text=True,
                                               stderr=subprocess.DEVNULL).strip()
            git('init'); git('config', 'user.name', 'Test fixture')
            git('config', 'user.email', 'fixture@example.invalid')
            p = Path(d); (p/'issues').mkdir()
            (p/'issues/current.json').write_text(json.dumps({'issue_number': '005'}))
            git('add', '.'); git('commit', '-m', 'Initial fixture'); first = git('rev-parse', 'HEAD')
            (p/'policy.txt').write_text('minimum 18, target 49')
            git('add', '.'); git('commit', '-m', 'Policy only'); second = git('rev-parse', 'HEAD')
            (p/'issues/current.json').write_text(json.dumps({'issue_number': '007'}))
            git('add', '.'); git('commit', '-m', 'New fixture issue'); third = git('rev-parse', 'HEAD')
            original_run = subprocess.run
            def run(args, **kw):
                return original_run(['git', '-C', d, *args[1:]], **kw)
            with patch('release_intent.subprocess.run', side_effect=run):
                self.assertFalse(issue_changed(first, second))
                self.assertTrue(issue_changed(second, third))
                self.assertTrue(issue_changed('0'*40, first))
                with self.assertRaises(ValueError):
                    issue_changed('a'*40, third)


if __name__ == '__main__':
    unittest.main()
