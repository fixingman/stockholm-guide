"""Regression guards for a complete 49-source editorial check and honest HTTP probing."""
import copy
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from source_coverage import audit
from source_sweep import LinkExtractor, discover_links, inspect, sweep
from source_review_checklist import build as build_review_checklist

ROOT = Path(__file__).resolve().parent


def registry():
    return json.loads((ROOT / "discovery_sources.json").read_text())


def checked_issue(reg=None):
    reg = reg or registry()
    now = datetime.now(timezone.utc)
    issue = {
        "issue_number": "006",
        "window_start": "2026-11-29",
        "window_end": "2026-12-12",
        "published_at": now.isoformat(),
        "research_coverage": {"source_scans": []}
    }
    for src in reg["sources"]:
        checked = [src["official_calendar_url"]] + src.get("additional_discovery_urls", [])
        issue["research_coverage"]["source_scans"].append({
            "source_id": src["id"],
            "checked_at": (now - timedelta(hours=3)).isoformat(),
            "status": "reviewed_no_fit",
            "review_method": "public_organizer_calendar",
            "reviewer": "Stockholm editorial agent",
            "checked_urls": checked,
            "window_review": {"window_start":issue["window_start"],"window_end":issue["window_end"],
                              "pagination_status":"window_exhausted","listing_pages":checked,
                              "unresolved_relevant_leads":[],
                              "completion_evidence":"Test fixture covers the entire issue-window listing."},
            "finding": f"Reviewed {src['name']} upcoming public programme; no suitable unique event found in this fixture."
        })
    return issue


class CoverageTests(unittest.TestCase):
    def test_complete_live_registry_passes(self):
        reg = registry()
        issue = checked_issue(reg)
        out = audit(issue, reg, strict=True)
        self.assertTrue(out["ready_for_source_coverage"], out["errors"])
        self.assertGreaterEqual(out["registered_count"], 49)
        self.assertEqual(out["registered_count"], len(reg["sources"]))
        self.assertEqual(out["reviewed_count"], len(reg["sources"]))
        self.assertEqual(out["not_checked_count"], 0)

    def test_one_missing_source_is_reported_without_blocking_minimum(self):
        reg = registry()
        issue = checked_issue(reg)
        issue["research_coverage"]["source_scans"].pop()
        result = audit(issue, reg, strict=True)
        self.assertTrue(result["ready_for_source_coverage"])
        self.assertEqual(result["not_checked_count"], 1)
        self.assertTrue(any("never examined" in x for x in result["warnings"]))

    def test_copied_boilerplate_not_accepted_as_49_distinct_reviews(self):
        reg = registry()
        issue = checked_issue(reg)
        for row in issue["research_coverage"]["source_scans"][:4]:
            row["finding"] = "Nothing was available anywhere in the programme."
        result = audit(issue, reg, strict=True)
        self.assertFalse(result["ready_for_source_coverage"])
        self.assertTrue(any("Boilerplate" in e for e in result["errors"]))

    def test_partial_window_or_unresolved_event_does_not_count_as_reviewed(self):
        reg = registry()
        issue = checked_issue(reg)
        row = issue["research_coverage"]["source_scans"][0]
        row["window_review"]["unresolved_relevant_leads"] = ["https://example.org/event"]
        result = audit(issue, reg, strict=True)
        self.assertTrue(result["ready_for_source_coverage"])
        self.assertEqual(result["reviewed_count"], len(reg["sources"])-1)
        self.assertTrue(any("unresolved relevant leads" in e for e in result["warnings"]))

    def test_http_probe_only_is_never_an_editorial_review(self):
        reg = registry()
        issue = checked_issue(reg)
        issue["research_coverage"]["source_scans"][0]["status"] = "index_reachable"
        result = audit(issue, reg, strict=True)
        self.assertTrue(result["ready_for_source_coverage"])
        self.assertTrue(any("probe-only" in x for x in result["warnings"]))

    def test_luma_requires_city_and_all_registered_category_urls(self):
        reg = registry()
        issue = checked_issue(reg)
        row = next(x for x in issue["research_coverage"]["source_scans"]
                   if x["source_id"] == "luma-stockholm")
        row["checked_urls"] = [row["checked_urls"][0]]
        result = audit(issue, reg, strict=True)
        self.assertTrue(result["ready_for_source_coverage"])
        self.assertTrue(any("mandatory Luma category" in x for x in result["warnings"]))

    def test_blocked_url_needs_two_retries_and_alternative(self):
        reg = registry()
        issue = checked_issue(reg)
        row = issue["research_coverage"]["source_scans"][0]
        row.update({
            "status": "blocked_after_retry",
            "finding": "Original calendar returns HTTP 403 and did not expose public content.",
            "attempts": [
                {"url": row["checked_urls"][0], "outcome": "HTTP 403"},
                {"url": row["checked_urls"][0], "outcome": "HTTP 403"}
            ],
            "alternate_search": "Searched original organizer publicly elsewhere; no confirmed event.",
        })
        self.assertTrue(audit(issue, reg, strict=True)["ready_for_source_coverage"])
        row["attempts"].pop()
        self.assertFalse(audit(issue, reg, strict=True)["ready_for_source_coverage"])
        row["attempts"].append({"url": row["checked_urls"][0], "outcome": "HTTP 403"})
        row.pop("alternate_search")
        self.assertFalse(audit(issue, reg, strict=True)["ready_for_source_coverage"])

    def test_too_many_blocked_is_an_incomplete_search(self):
        reg = registry()
        issue = checked_issue(reg)
        for row in issue["research_coverage"]["source_scans"][:max(2, len(reg["sources"])//5)+1]:
            row.update({
                "status": "blocked_after_retry",
                "attempts": [{"url":row["checked_urls"][0],"outcome":"HTTP 403"}]*2,
                "alternate_search":"Attempted public event search through alternate host.",
            })
        self.assertFalse(audit(issue, reg, strict=True)["ready_for_source_coverage"])

    def test_stale_or_fake_future_review_blocks(self):
        reg = registry()
        issue = checked_issue(reg)
        issue["research_coverage"]["source_scans"][0]["checked_at"] = (
            datetime.now(timezone.utc)-timedelta(days=6)).isoformat()
        out = audit(issue, reg, strict=True)
        self.assertTrue(out["ready_for_source_coverage"])
        self.assertEqual(out["reviewed_count"], 48)

    def test_issue009_full_review_persists_but_freshness_is_separate(self):
        reg = registry()
        issue = checked_issue(reg)
        issue.update(issue_number="009", window_start="2026-12-20", window_end="2027-01-02")
        from source_coverage import active_source
        active = {s["id"] for s in reg["sources"] if active_source(s, issue)}
        rows = [r for r in issue["research_coverage"]["source_scans"] if r["source_id"] in active][:18]
        issue["research_coverage"]["source_scans"] = rows
        for row in rows:
            row["checked_at"] = "2026-12-17T09:10:00+01:00"
            row["window_review"].update(window_start=issue["window_start"], window_end=issue["window_end"])
        before = datetime.fromisoformat("2026-12-20T09:00:00+01:00")
        after = datetime.fromisoformat("2026-12-20T22:00:00+01:00")
        for now, expected_fresh in ((before, 18), (after, 0)):
            issue["published_at"] = now.isoformat()
            result = audit(issue, reg, as_of=now)
            self.assertTrue(result["ready_for_source_coverage"], result["errors"])
            self.assertEqual(result["reviewed_count"], 18)
            self.assertEqual(result["fresh_reviewed_count"], expected_fresh)
            self.assertEqual(len(result["freshness_recheck_ids"]), 18-expected_fresh)
        original = rows[0]["checked_at"]
        rows[0]["freshness_recheck"] = {
            "checked_at": after.isoformat(), "checked_urls": [rows[0]["checked_urls"][0]],
            "outcome": "unchanged", "finding": "Fixture: original published programme still unchanged."
        }
        result = audit(issue, reg, as_of=after)
        self.assertEqual(result["reviewed_count"], 18)
        self.assertEqual(result["fresh_reviewed_count"], 1)
        self.assertEqual(rows[0]["checked_at"], original)
        rows[0]["freshness_recheck"]["checked_urls"] = ["https://unrelated.example"]
        self.assertEqual(audit(issue, reg, as_of=after)["fresh_reviewed_count"], 0)
        # A recheck cannot rescue a pre-window, wrong-window, or probe review.
        for value in ("2026-12-17T08:59:59+01:00", "2026-12-21T09:00:00+01:00"):
            rows[0]["checked_at"] = value
            result = audit(issue, reg, as_of=after)
            self.assertFalse(result["ready_for_source_coverage"])
            self.assertEqual(result["reviewed_count"], 17)
        rows[0]["checked_at"] = original
        rows[0]["window_review"]["unresolved_relevant_leads"] = ["https://example.org/pending"]
        self.assertFalse(audit(issue, reg, as_of=after)["ready_for_source_coverage"])

    def test_late_coverage_does_not_waive_event_freshness(self):
        from final_freshness import audit_freshness
        now = datetime.fromisoformat("2026-12-20T22:00:00+01:00")
        event = {"title":"Fixture", "final_review":{
            "checked_at":"2026-12-19T21:59:00+01:00",
            "organizer_source_url":"https://example.org/event",
            "event_status":"scheduled","booking_status":"available"}}
        result = audit_freshness({"issue_number":"009","date_range":"fixture","top3":[event]}, now=now)
        self.assertFalse(result["ready_for_send"])
        self.assertTrue(any("outside 24h" in e for e in result["errors"]))

    def test_exact_18_pass_17_fail_and_target_stays_49(self):
        reg = registry()
        issue = checked_issue(reg)
        issue['research_coverage']['source_scans'] = issue['research_coverage']['source_scans'][:18]
        result = audit(issue, reg)
        self.assertTrue(result['ready_for_source_coverage'], result['errors'])
        self.assertEqual(result['minimum_reviewed_count'], 18)
        self.assertEqual(result['target_reviewed_count'], 49)
        self.assertEqual(result['not_checked_count'], 31)
        self.assertFalse(result['coverage_complete'])
        issue['research_coverage']['source_scans'].pop()
        self.assertFalse(audit(issue, reg)['ready_for_source_coverage'])

    def test_invalid_18th_review_cannot_satisfy_minimum(self):
        reg = registry()
        issue = checked_issue(reg)
        issue['research_coverage']['source_scans'] = issue['research_coverage']['source_scans'][:18]
        for defect in ('scope', 'stale', 'probe', 'unresolved'):
            broken = copy.deepcopy(issue)
            row = broken['research_coverage']['source_scans'][-1]
            if defect == 'scope':
                row.pop('window_review')
            elif defect == 'stale':
                row['checked_at'] = (datetime.now(timezone.utc)-timedelta(days=6)).isoformat()
            elif defect == 'probe':
                row['status'] = 'index_reachable'
            else:
                row['window_review']['unresolved_relevant_leads'] = ['https://example.org/pending']
            result = audit(broken, reg)
            self.assertFalse(result['ready_for_source_coverage'], defect)
            self.assertEqual(result['reviewed_count'], 17)

    def test_documented_blocked_source_never_counts_toward_18(self):
        reg = registry()
        issue = checked_issue(reg)
        rows = issue['research_coverage']['source_scans'][:18]
        issue['research_coverage']['source_scans'] = rows
        row = rows[-1]
        row.update(status='blocked_after_retry',
                   attempts=[{'url':row['checked_urls'][0], 'outcome':'HTTP 403'}]*2,
                   alternate_search='Searched public alternate organizer listings without success.')
        result = audit(issue, reg)
        self.assertFalse(result['ready_for_source_coverage'])
        self.assertEqual(result['reviewed_count'], 17)
        self.assertEqual(result['blocked_count'], 1)

    def test_duplicate_and_unknown_ids_still_block(self):
        reg = registry()
        issue = checked_issue(reg)
        issue['research_coverage']['source_scans'].append(copy.deepcopy(issue['research_coverage']['source_scans'][0]))
        self.assertFalse(audit(issue, reg)['ready_for_source_coverage'])
        issue['research_coverage']['source_scans'][-1]['source_id'] = 'invented'
        self.assertFalse(audit(issue, reg)['ready_for_source_coverage'])

    def test_old_safely_sent_issue_not_retroactively_invalidated(self):
        reg = registry()
        old = {"issue_number":"005", "published_at":"2026-11-22T16:46:51+01:00"}
        self.assertTrue(audit(old, reg, strict=True)["ready_for_source_coverage"])
        self.assertEqual(audit(old, reg, strict=True)["policy"], "historical-exemption")


    def test_active_scope_preserves_known_inactive_evidence_without_counting_it(self):
        reg = registry()
        issue = checked_issue(reg)
        issue["issue_number"] = "007"
        issue.update(window_start="2026-12-06", window_end="2026-12-19")
        for row in issue["research_coverage"]["source_scans"]:
            row["window_review"].update(window_start=issue["window_start"], window_end=issue["window_end"])
        result = audit(issue, reg, strict=True)
        self.assertTrue(result["ready_for_source_coverage"], result["errors"])
        self.assertEqual(result["registered_count"], 43)
        self.assertEqual(result["historical_registry_count"], 49)
        self.assertEqual(result["reviewed_count"], 43)
        self.assertEqual(set(result["policy_excluded_ids"]),
                         {"eken-marknad", "stockholm-events-cross-index", "stockholm-filmfestival",
                          "meetup-stockholm", "resident-advisor", "nattoga"})
        self.assertEqual(result["minimum_reviewed_count"], 18)
        # Inactive provenance does not relax duplicate or unknown-ID checks.
        issue["research_coverage"]["source_scans"].append(dict(issue["research_coverage"]["source_scans"][-1]))
        self.assertFalse(audit(issue, reg, strict=True)["ready_for_source_coverage"])


class SourceProbeTests(unittest.TestCase):
    def test_html_extracts_research_leads_without_confirming_them(self):
        parser = LinkExtractor()
        parser.feed('<title>Culture</title><a href="/events/2026-12-concert">Concert</a>'
                    '<a href="/privacy">Privacy</a><a href="/kalender/">Programme</a>')
        found = discover_links("https://example.org/", parser.links)
        self.assertEqual(len(found), 2)
        self.assertTrue(all(x["unverified"] for x in found))
        self.assertTrue(all(x["url"].startswith("https://") for x in found))

    def test_every_registered_source_is_probed_even_if_blocked(self):
        sample = {"sources": [
            {"id":"a","name":"A", "official_calendar_url":"https://a.example/events/"},
            {"id":"b","name":"B", "official_calendar_url":"https://b.example/events/"},
        ]}
        def fake_fetch(url, timeout=12):
            if url.startswith("https://b."):
                return {"url":url,"status":"blocked","http_code":403,"error":"HTTP 403"}
            return {"url":url,"status":"reachable","http_code":200,
                    "final_url":url,"page_title":"Upcoming",
                    "links":[("/events/2026-concert","December concert")]}
        with patch("source_sweep.fetch", side_effect=fake_fetch):
            result=sweep(sample, max_workers=2, retries=2)
        self.assertEqual(result["attempted_count"], 2)
        self.assertEqual(result["index_reachable_count"], 1)
        self.assertEqual(result["editorially_reviewed_count"], 0)
        self.assertTrue(all(x["editorial_review_status"]=="NOT_REVIEWED" for x in result["sources"]))
        self.assertEqual(len(result["sources"][1]["attempts"]), 2)



class ChecklistTests(unittest.TestCase):
    def test_handoff_has_every_source_but_no_false_reviews(self):
        reg = registry()
        observed = {
            "sources": [
                {"source_id": x["id"], "probe_status": "index_reachable",
                 "candidate_links": [{"url": x["official_calendar_url"],
                                      "label": x["name"], "unverified": True}]}
                for x in reg["sources"]
            ],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        handoff = build_review_checklist(reg, observed)
        self.assertEqual(handoff["registry_count"], len(reg["sources"]))
        self.assertEqual(handoff["accounted_for_count"], len(reg["sources"]))
        self.assertEqual(len(handoff["rows"]), len(reg["sources"]))
        self.assertEqual(len({x["source_id"] for x in handoff["rows"]}), len(reg["sources"]))
        self.assertTrue(all(x["status"] == "NOT_REVIEWED" and x["checked_at"] is None
                            for x in handoff["rows"]))
        luma = next(x for x in handoff["rows"] if x["source_id"] == "luma-stockholm")
        self.assertEqual(len(luma["required_urls"]),
                         1 + len(reg["sources"][[x["id"] for x in reg["sources"]].index("luma-stockholm")].get("additional_discovery_urls", [])))
        self.assertFalse(audit({
            "issue_number": "006", "published_at": datetime.now(timezone.utc).isoformat(),
            "research_coverage": {"source_scans": handoff["rows"]},
        }, reg, strict=True)["ready_for_source_coverage"])

    def test_stale_or_incomplete_probe_cannot_create_false_complete_checklist(self):
        reg = registry()
        observed = {"sources": [{"source_id": x["id"]}
                                for x in reg["sources"][:-1]]}
        with self.assertRaises(ValueError):
            build_review_checklist(reg, observed)


if __name__ == "__main__":
    unittest.main()
