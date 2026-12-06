"""Regression suite for pre-send delivery manifest and Gmail read-back."""
import json
import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path

from delivery_guard import assess, create_manifest, extract_html_from_mime, verify_sent_html, requires_featured_photos
from render_minimal import render

ROOT = Path(__file__).resolve().parent


class DeliveryGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / "guide_data.json").read_text())
        with tempfile.TemporaryDirectory() as directory:
            _, cls.html = render(ROOT / "guide_data.json", Path(directory) / "email.html",
                                 "https://fixingman.github.io/stockholm-guide/assets")

    def test_complete_sample_passes_offline(self):
        result = assess(self.data, self.html)
        self.assertTrue(result["ready_for_delivery"], result["errors"])
        self.assertEqual(result["total_event_rows"], 24)
        self.assertEqual(len(result["featured_images"]), 3)
        self.assertEqual(result["inline_fallbacks"], 0)

    def test_explicitly_empty_unavailable_section_passes(self):
        data = json.loads(json.dumps(self.data))
        data["unavailable"] = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "issue.json"
            path.write_text(json.dumps(data))
            _, html = render(path, Path(directory) / "outgoing.html",
                             "https://fixingman.github.io/stockholm-guide/assets")
        report = assess(data, html)
        self.assertTrue(report["ready_for_delivery"], report["errors"])
        self.assertNotIn("No unavailable events confirmed for this edition.", html)
        self.assertNotIn("Unavailable / sold out", html)
        self.assertEqual(report["total_event_rows"], 22)
        self.assertEqual(report["section_titles"], ["Top 3 picks", "New discoveries", "Worth reconsidering"])
        from html import unescape
        self.assertIn(data["disclaimer"], unescape(html))
        from email_client_qa import inspect_static
        self.assertTrue(inspect_static(html)["ok"])
        self.assertFalse(inspect_static(html.replace("New discoveries", "Wrong heading", 1))["ok"])
        self.assertFalse(assess(self.data, html)["ready_for_delivery"])

    def test_nonempty_unavailable_section_remains_visible(self):
        from email_client_qa import inspect_static
        report = assess(self.data, self.html)
        self.assertTrue(report["ready_for_delivery"], report["errors"])
        self.assertEqual(report["section_titles"][-1], "Unavailable / sold out")
        self.assertEqual(len(report["section_titles"]), 4)
        self.assertTrue(inspect_static(self.html)["ok"])

    def test_missing_unavailable_section_still_fails(self):
        data = json.loads(json.dumps(self.data))
        del data["unavailable"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "issue.json"
            path.write_text(json.dumps(data))
            with self.assertRaises(AssertionError):
                render(path, Path(directory) / "outgoing.html",
                       "https://fixingman.github.io/stockholm-guide/assets")
        self.assertFalse(assess(data, self.html)["ready_for_delivery"])

    def test_old_placeholder_delivery_is_blocked(self):
        bad = self.html.replace(self.data["top3"][0]["image_url"], "https://example.com/event-placeholder-thumb.jpg")
        report = assess(self.data, bad)
        self.assertFalse(report["ready_for_delivery"])
        self.assertTrue(any("placeholder" in e.lower() for e in report["errors"]))

    def test_missing_black_header_blocks_delivery(self):
        bad = self.html.replace("background:#161616;", "background:#eee;", 1)
        report = assess(self.data, bad)
        self.assertFalse(report["ready_for_delivery"])
        self.assertIn("Missing or altered black section-title strips", report["errors"])

    def test_incomplete_event_rows_blocks_delivery(self):
        bad = self.html.replace('class="event-card-link"', 'class="something-else"', 1)
        self.assertFalse(assess(self.data, bad)["ready_for_delivery"])

    def test_duplicate_event_image_is_blocked(self):
        first=self.data["top3"][0]["image_url"]
        second=self.data["top3"][1]["image_url"]
        data=json.loads(json.dumps(self.data))
        data["top3"][1]["image_url"]=first
        html=self.html.replace(second, first)
        self.assertFalse(assess(data, html)["ready_for_delivery"])

    def test_image_download_failure_blocks_delivery(self):
        result=assess(self.data, self.html, network=True,
                      checker=lambda url: {"url": url, "ok": False, "reason": "remote server refused"})
        self.assertFalse(result["ready_for_delivery"])
        self.assertEqual(len(result["image_checks"]), 3)

    def test_production_requires_three_real_featured_photos(self):
        data=json.loads(json.dumps(self.data))
        data["top3"][0]["image_verified"]=False
        data["top3"][0].pop("image_url", None)
        data["top3"][0].pop("image_cache_file", None)
        with tempfile.TemporaryDirectory() as directory:
            issue=Path(directory)/"issue.json"
            issue.write_text(json.dumps(data))
            _, html=render(issue, Path(directory)/"outgoing.html",
                           "https://fixingman.github.io/stockholm-guide/assets")
        # Visual fallback is still available for drafting and owner-only smoke tests.
        preview=assess(data, html)
        self.assertTrue(preview["ready_for_delivery"], preview["errors"])
        self.assertEqual(preview["inline_fallbacks"], 1)
        # Production must fail until the image is independently verified and reachable.
        result=assess(data, html, require_featured_photos=True)
        self.assertFalse(result["ready_for_delivery"])
        self.assertTrue(any("Production image-quality gate" in e for e in result["errors"]))

    def test_production_with_three_verified_images_passes_offline(self):
        result=assess(self.data, self.html, require_featured_photos=True)
        self.assertTrue(result["ready_for_delivery"], result["errors"])
        self.assertEqual(result["inline_fallbacks"],0)

    def test_404_image_blocks_live_delivery_even_if_metadata_says_verified(self):
        def broken(url):
            return {"url":url, "ok":False, "reason":"HTTP Error 404: Not Found"}
        result=assess(self.data,self.html,network=True,checker=broken,
                      require_featured_photos=True)
        self.assertFalse(result["ready_for_delivery"])
        self.assertEqual(len(result["image_checks"]),3)
        self.assertTrue(any("404" in error for error in result["errors"]))

    def test_live_image_error_is_not_silently_a_fallback(self):
        def mixed(url):
            if url == self.data["top3"][2]["image_url"]:
                return {"url":url,"ok":False,"reason":"HTTP Error 404: Not Found"}
            return {"url":url,"ok":True,"warning":None}
        report=assess(self.data,self.html,network=True,checker=mixed,
                      require_featured_photos=True)
        self.assertFalse(report["ready_for_delivery"])
        self.assertEqual(report["inline_fallbacks"],0)
        self.assertEqual(len(report["featured_images"]),3)
        self.assertTrue(any("404" in e for e in report["errors"]))

    def test_missing_image_and_broken_image_have_distinct_errors(self):
        data=json.loads(json.dumps(self.data))
        data["top3"][0]["image_verified"]=False
        data["top3"][0].pop("image_url",None)
        data["top3"][0].pop("image_cache_file",None)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"issue.json"
            path.write_text(json.dumps(data))
            _,html=render(path,Path(directory)/"email.html",
                          "https://fixingman.github.io/stockholm-guide/assets")
        report=assess(data,html,network=True,require_featured_photos=True,
                      checker=lambda url: {"url":url,"ok":False,"reason":"HTTP Error 404: Not Found"})
        self.assertFalse(report["ready_for_delivery"])
        self.assertTrue(any("Production image-quality gate" in e for e in report["errors"]))
        self.assertTrue(any("404" in e for e in report["errors"]))

    def test_visual_test_requires_photos_even_for_owner_only_rehearsal(self):
        self.assertTrue(requires_featured_photos({"rehearsal": True, "visual_test": True}))
        self.assertTrue(requires_featured_photos({"rehearsal": False}))
        self.assertTrue(requires_featured_photos({}))
        self.assertFalse(requires_featured_photos({"rehearsal": True}))

    def test_visual_rehearsal_fails_with_three_fallbacks(self):
        data=json.loads(json.dumps(self.data))
        data["rehearsal"]=True
        data["visual_test"]=True
        for item in data["top3"]:
            item["image_verified"]=False
            item.pop("image_url",None)
            item.pop("image_cache_file",None)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"test.json"
            path.write_text(json.dumps(data))
            _,html=render(path,Path(directory)/"test.html",
                          "https://fixingman.github.io/stockholm-guide/assets")
        self.assertTrue(requires_featured_photos(data))
        result=assess(data,html,require_featured_photos=requires_featured_photos(data))
        self.assertFalse(result["ready_for_delivery"])
        self.assertEqual(result["inline_fallbacks"],3)
        self.assertTrue(any("Production image-quality gate" in e for e in result["errors"]))

    def test_visual_rehearsal_accepts_three_verified_images_without_network(self):
        data=json.loads(json.dumps(self.data))
        data["rehearsal"]=True
        data["visual_test"]=True
        result=assess(data,self.html,require_featured_photos=requires_featured_photos(data))
        self.assertTrue(result["ready_for_delivery"],result["errors"])
        self.assertEqual(len(result["featured_images"]),3)
        self.assertEqual(result["inline_fallbacks"],0)

    def test_manifest_and_sent_mime_match(self):
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory)
            data=d/"issue.json"
            html_file=d/"email.html"
            data.write_text(json.dumps(self.data))
            html_file.write_text(self.html)
            manifest=create_manifest(data, html_file, network=False)
            self.assertTrue(manifest["ready_for_delivery"])
            email=EmailMessage()
            email["Subject"]="[TEST] Newsletter"
            email.set_content("Text alternative")
            email.add_alternative(self.html, subtype="html")
            received=extract_html_from_mime(email.as_bytes())
            self.assertTrue(verify_sent_html(received, manifest)["matched"])
            self.assertFalse(verify_sent_html(received+"<!-- changed -->", manifest)["matched"])

    def test_sent_mime_missing_html_fails(self):
        email=EmailMessage()
        email.set_content("Only plain text")
        with self.assertRaises(ValueError):
            extract_html_from_mime(email.as_bytes())


if __name__ == "__main__":
    unittest.main()
