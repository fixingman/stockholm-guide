"""Structural regression for unattended release/notification workflow scripts."""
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
        for name in ("source-sweep.yml", "newsletter-watchdog.yml"):
            path = ROOT / ".github/workflows" / name
            scripts = bash_blocks(path)
            self.assertGreaterEqual(len(scripts), 2, name)
            for i, script in enumerate(scripts):
                run = subprocess.run(["bash", "-n"], input=script, text=True,
                                     capture_output=True, check=False)
                self.assertEqual(run.returncode, 0, f"{name} block {i}: {run.stderr}")

    def test_failure_notification_is_separate_from_private_subscriber_send(self):
        text = (ROOT / ".github/workflows/newsletter-watchdog.yml").read_text()
        self.assertIn("issues: write", text)
        self.assertIn("--assignee fixingman", text)
        self.assertIn("workflow_run:", text)
        self.assertIn("schedule:", text)
        self.assertNotIn("BCC", text)
        self.assertNotIn("gmail.send", text.lower())
        self.assertNotIn("smtp", text.lower())

    def test_source_sweep_publishes_dated_packet_and_scaffold(self):
        text = (ROOT / ".github/workflows/source-sweep.yml").read_text()
        self.assertIn("research/editorial-handoff.json", text)
        self.assertIn("research/next-issue-scaffold.json", text)
        self.assertIn("editorial_handoff.py", text)
        self.assertIn("editorially_reviewed_count", text)


if __name__ == "__main__":
    unittest.main()
