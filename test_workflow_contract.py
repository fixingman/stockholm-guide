"""Structural regression for unattended release/notification workflow scripts."""
import os
import tempfile
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def bash_blocks(path):
    lines = path.read_text().splitlines()
    scripts = []
    for i, line in enumerate(lines):
        if not line.strip().startswith("run: |"):
            continue
        indent = len(line) - len(line.lstrip())
        body = []
        for next_line in lines[i+1:]:
            if not next_line.strip():
                body.append("")
                continue
            leading = len(next_line) - len(next_line.lstrip())
            if leading <= indent:
                break
            body.append(next_line[indent+2:])
        scripts.append("\n".join(body) + "\n")
    return scripts


class ReleaseWorkflowTests(unittest.TestCase):
    def test_every_multiline_bash_step_parses(self):
        for name in ("source-sweep.yml", "newsletter-watchdog.yml", "editorial-lifecycle.yml", "weekly-release-gate.yml", "release-handoff-smoke.yml", "owner-handoff-runtime.yml", "pages.yml", "e2e-test-email.yml"):
            path = ROOT / ".github/workflows" / name
            scripts = bash_blocks(path)
            self.assertGreaterEqual(len(scripts), 1 if name in ("owner-handoff-runtime.yml", "editorial-lifecycle.yml") else 2, name)
            for i, script in enumerate(scripts):
                run = subprocess.run(["bash", "-n"], input=script, text=True,
                                     capture_output=True, check=False)
                self.assertEqual(run.returncode, 0, f"{name} block {i}: {run.stderr}")

    def test_lifecycle_recovery_uses_existing_serialized_no_email_prepare(self):
        text = (ROOT / ".github/workflows/editorial-lifecycle.yml").read_text()
        push = text.split("  push:", 1)[1].split("  pull_request:", 1)[0]
        self.assertIn("- 'research/lifecycle-recovery/**'", push)
        self.assertIn("- issues/current.json", push)
        self.assertIn("- issues/production-delivery-history.json", push)
        self.assertIn("cron: '17 5,8,11,14,17,20 * * 0,1,4,5,6'", text)
        self.assertIn("test_workflow_contract", text.split("  prepare:", 1)[0])
        self.assertIn("needs: regression", text)
        prefetch = text.split("  public-evidence-prefetch:", 1)[1]
        self.assertIn("github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'", prefetch)
        self.assertIn("- 'research/checkpoints/**'", push)
        self.assertIn("github.ref == 'refs/heads/main'", text)
        self.assertIn("group: stockholm-editorial-lifecycle", text)
        self.assertIn("cancel-in-progress: false", text)
        self.assertIn("python3 edition_lifecycle.py", text)
        self.assertIn("git reset --hard origin/main", text)
        self.assertIn("git push origin HEAD:main", text)
        self.assertNotIn("--force", text)
        self.assertNotIn("gmail", text.lower())
        self.assertNotIn("smtp", text.lower())
        self.assertNotIn("release_authorization.py", text)
        add_lines = [line for line in text.splitlines() if "git add " in line]
        self.assertFalse(any("current.json" in line for line in add_lines))

    def test_prefetch_retries_only_exact_snapshot_race(self):
        path = ROOT / ".github/workflows/editorial-lifecycle.yml"
        plan = next(s for s in bash_blocks(path) if "editorial_evidence.py" in s and "--plan" in s)
        mock = r'''
git() { :; }
sleep() { :; }
python3() {
    n=$(cat "$COUNTER" 2>/dev/null || echo 0)
    n=$((n+1))
    echo "$n" > "$COUNTER"
    case "$MODE" in
      transient) if [ "$n" -gt 1 ]; then echo "PREFETCH_NEEDED fixture"; return 0; fi ;;
      inactive) echo "NO_ACTIVE_SCOPE"; return 0 ;;
      unrelated) echo "ValueError: unsafe other failure" >&2; return 2 ;;
    esac
    echo "ValueError: Draft blob does not match scope and dispatch" >&2
    return 1
}
'''
        for mode, count, status, needed in (
            ("transient", 2, 0, "needed=true"),
            ("persistent", 3, 1, None),
            ("unrelated", 1, 2, None),
            ("inactive", 1, 0, "needed=false"),
        ):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as d:
                counter, output = Path(d)/"count", Path(d)/"output"
                env = dict(os.environ, MODE=mode, COUNTER=str(counter), GITHUB_OUTPUT=str(output))
                run = subprocess.run(["bash"], input=mock+plan, text=True, capture_output=True, env=env)
                self.assertEqual(run.returncode, status, run.stderr)
                self.assertEqual(counter.read_text().strip(), str(count))
                if needed is None:
                    self.assertFalse(output.exists())
                else:
                    self.assertEqual(output.read_text().strip(), needed)

    def test_failure_notification_is_separate_from_private_subscriber_send(self):
        text = (ROOT / ".github/workflows/newsletter-watchdog.yml").read_text()
        self.assertIn("issues: write", text)
        self.assertIn("--assignee fixingman", text)
        self.assertIn("workflow_run:", text)
        self.assertIn("schedule:", text)
        self.assertNotIn("BCC", text)
        self.assertNotIn("gmail.send", text.lower())
        self.assertNotIn("smtp", text.lower())

    def test_production_validation_requires_an_intentional_current_issue(self):
        text = (ROOT / '.github/workflows/weekly-release-gate.yml').read_text()
        self.assertIn("needs.release-intent.outputs.validate == 'true'", text)
        self.assertIn('regression-checks:', text)
        self.assertIn('release_intent.py', text)
        self.assertIn('--freshness-strict', text)
        self.assertIn('--editorial-strict', text)
        self.assertIn('--network', text)

    def test_new_production_path_preserves_candidate_and_requires_delivery_history(self):
        draft = (ROOT / ".github/workflows/owner-issue006-preflight.yml").read_text()
        release = (ROOT / ".github/workflows/weekly-release-gate.yml").read_text()
        self.assertIn("fully-validated-production-candidate", draft)
        self.assertIn("production-candidate", draft)
        self.assertIn("verify_published_candidate.py", release)
        self.assertIn("--history issues/production-delivery-history.json", release)
        self.assertIn("steps.candidate.outputs.reuse == 'false'", release)

    def test_archival_transport_fixture_cannot_replace_live_owner_artifacts(self):
        text = (ROOT / '.github/workflows/release-handoff-smoke.yml').read_text()
        self.assertIn('contents: read', text)
        self.assertNotIn('publish_verified_release.sh smoke-release', text)
        self.assertIn('historical-transport-fixture-only', text)

    def test_private_runtime_bundle_is_dependency_free_and_contains_no_private_payload(self):
        text=(ROOT / '.github/workflows/owner-handoff-runtime.yml').read_text()
        self.assertIn('python -S -m unittest',text)
        self.assertIn('contents: read',text)
        self.assertIn('runtime_commit_sha',text)
        self.assertNotIn('recipient-config',text)
        self.assertNotIn('received.eml',text)
        self.assertNotIn('owner-test-receipt.json',text)

    def test_source_sweep_publishes_dated_packet_and_scaffold(self):
        text = (ROOT / ".github/workflows/source-sweep.yml").read_text()
        self.assertIn("research/editorial-handoff.json", text)
        self.assertIn("research/next-issue-scaffold.json", text)
        self.assertIn("editorial_handoff.py", text)
        self.assertIn("editorially_reviewed_count", text)


    def test_research_checkpoints_refresh_queue_but_do_not_deploy_pages(self):
        pages = (ROOT / ".github/workflows/pages.yml").read_text()
        lifecycle = (ROOT / ".github/workflows/editorial-lifecycle.yml").read_text()
        self.assertIn("paths:", pages)
        self.assertNotIn("paths-ignore:", pages)
        self.assertNotIn("- issues/next-draft.json", pages)
        self.assertNotIn("- research/**", pages)
        self.assertIn("- issues/current.json", pages)
        self.assertIn("- issues/calendar-current.json", pages)
        self.assertNotIn("- issues/**", pages)
        self.assertIn("- issues/next-draft.json", lifecycle)
        self.assertIn("research_workpack.py --handoff", lifecycle)
        self.assertIn("research/workpacks", lifecycle)
        self.assertIn("workflow_dispatch:", pages)


if __name__ == "__main__":
    unittest.main()
