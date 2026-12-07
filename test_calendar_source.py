import json
import tempfile
import unittest
from pathlib import Path
from calendar_source import selected_source
from build_calendar import build_data
from test_calendar import sample

class CalendarSourceTests(unittest.TestCase):
    def test_calendar_only_snapshot_does_not_change_production(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"issues").mkdir()
            current=root/"issues/current.json"
            override=root/"issues/calendar-current.json"
            def write(path,start,mode):
                path.write_text(json.dumps({"window_start":start,"release_mode":mode,
                    "draft_status":"editorially_complete"}))
            write(current,"2026-11-29","production")
            original=current.read_bytes()
            self.assertEqual(selected_source(root),current)
            write(override,"2026-12-06","owner_only")
            self.assertEqual(selected_source(root),override)
            self.assertEqual(current.read_bytes(),original)
            write(current,"2026-12-06","production")
            self.assertEqual(selected_source(root),current)
            write(current,"2026-12-13","production")
            self.assertEqual(selected_source(root),current)

    def test_incomplete_override_not_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"issues").mkdir()
            (root/"issues/current.json").write_text(json.dumps({"window_start":"2026-11-29"}))
            (root/"issues/calendar-current.json").write_text(json.dumps({"window_start":"2026-12-06","draft_status":"research_in_progress"}))
            with self.assertRaises(ValueError): selected_source(root)

    def test_distinct_showtime_urls_are_preserved(self):
        issue=sample()
        first=issue["top3"][0]
        issue["new_discoveries"].append(dict(first,url=first["url"]+"?showtime=2",
                event_start="2026-12-01T19:00:00+01:00", dates="1 Dec 19:00"))
        data=build_data(issue)
        screenings=[e for e in data["events"] if e["title"]==first["title"]]
        self.assertEqual(len(screenings),2)
        self.assertEqual(len({e["ical_url"] for e in screenings}),2)

if __name__=="__main__":
    unittest.main()
