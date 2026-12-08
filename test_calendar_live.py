#!/usr/bin/env python3
"""No-email acceptance test of the LIVE GitHub Pages Stockholm Guide calendar.

Runs in GitHub Actions with Chromium. Checks public HTTP, JS and CSS loading,
real FullCalendar interactions, issue data, organizer links, filters and phone UI.
No private subscriber or Gmail data is accessed.
"""
import json
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright
from calendar_release_check import validate_calendar

URL = "https://fixingman.github.io/stockholm-guide/calendar.html"
from calendar_source import selected_source
EXPECTED = json.loads(selected_source().read_text(encoding="utf-8"))
REPORT = Path("live-calendar-test-report.json")


def assert_that(ok, message):
    if not ok:
        raise AssertionError(message)


def run():
    checks = []
    failures = []
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1180, "height": 880}, device_scale_factor=1)
            page.on("pageerror", lambda error: errors.append(str(error)))
            data = None
            for attempt in range(7):
                response = page.goto(URL, wait_until="domcontentloaded", timeout=45000)
                if response and response.status == 200:
                    try:
                        data = json.loads(page.locator("#calendar-data").text_content(timeout=15000))
                    except Exception:
                        data = None
                    if data and all(data.get(k) == EXPECTED.get(k)
                                    for k in ("issue_number", "published_at", "date_range")):
                        break
                time.sleep(6)
            assert_that(response is not None and response.status == 200, "Public calendar URL did not return HTTP 200")
            assert_that(data is not None, "Missing embedded public calendar JSON")
            assert_that(data["issue_number"] == EXPECTED["issue_number"],
                        f"Stale public edition {data['issue_number']!r}, expected {EXPECTED['issue_number']!r}")
            checks.append("Live URL HTTP 200; current issue number matches repository")
            assert_that(data["event_count"] == len(data["events"]), "Event count differs from visible source data")
            assert_that(len(data["events"]) >= 15, "Calendar unexpectedly sparse")
            expected_picks = {x["title"] for x in EXPECTED["top3"]}
            actual_picks = {x["title"] for x in data["events"] if x["section"] == "top3"}
            assert_that(expected_picks == actual_picks, "Current Top 3 differ from issue data")
            assert_that(all(e["url"].startswith("https://") and "@" not in e["url"].split("/")[2]
                            for e in data["events"]), "Unsafe public event link")
            assert_that(all(e["section"] != "unavailable" for e in data["events"]),
                        "An unavailable event is presented as bookable")
            checks.append(f"Editorial data: {len(data['events'])} experiences, 3 exact current Top Picks, HTTPS organizers")
            page.locator(".fc-daygrid").wait_for(timeout=30000)
            assert_that(page.locator(".fc-daygrid-event").count() >= 1, "No real events in FullCalendar month grid")
            assert_that(not errors, f"Browser JavaScript error(s): {errors[:3]}")
            checks.append("FullCalendar JavaScript loaded and populated real month grid")

            assert_that(page.locator('link[href="./calendar.css"]').count() == 1, "Missing calendar CSS")
            assert_that(page.locator('script[src="./calendar.js"]').count() == 1, "Missing local adapter")
            style = page.evaluate("getComputedStyle(document.querySelector('.calendar-shell')).borderTopStyle")
            assert_that(style != "none", "Website stylesheet not applied")
            checks.append("Live calendar CSS and JS loaded")

            subscribe = page.get_by_role("link", name="Subscribe to calendar")
            assert_that(subscribe.get_attribute("href").startswith("webcal://"), "No calendar subscription handler")
            feed_url = "https://fixingman.github.io/stockholm-guide/calendar.ics"
            feed_response = page.request.get(feed_url, timeout=20000, headers={"Cache-Control": "no-cache"})
            assert_that(feed_response.status == 200, "Subscription feed URL unavailable")
            feed_bytes = feed_response.body()
            release_errors = validate_calendar(EXPECTED, data, feed_bytes)
            assert_that(not release_errors, "Published page/feed mismatch: " + "; ".join(release_errors))
            checks.append("Published page and subscription feed exactly match the canonical edition")
            assert_that(feed_bytes.startswith(b"BEGIN:VCALENDAR\r\n"), "Not a valid iCalendar feed")
            assert_that(feed_bytes.count(b"BEGIN:VEVENT") >= 1, "Subscription feed has no dated entries")
            assert_that(page.get_by_role("button", name="Copy feed URL").count() == 1,
                        "Missing manual subscription URL copy control")
            checks.append("Public iCalendar subscription feed and setup controls available")

            page.get_by_role("button", name="All events", exact=True).click()
            page.locator(".fc-list").wait_for(timeout=12000)
            assert_that(page.locator(".fc-list-event").count() >= 3, "Agenda list is empty")
            checks.append("Maintained FullCalendar agenda/list view functions")

            page.get_by_role("button", name="Top picks", exact=True).click()
            page.wait_for_timeout(150)
            initial_month = guide_month = data.get("display_start", data["window_start"])[:7]
            picks_visible = [e for e in data["events"] if e["section"] == "top3"
                             and e["date"] and e["date"].startswith(initial_month)]
            if not picks_visible:
                page.locator(".fc-next-button").click()
                candidates = [e for e in data["events"] if e["section"] == "top3"
                              and e["date"] and e["date"][:7] != guide_month]
                initial_month = candidates[0]["date"][:7] if candidates else guide_month
                picks_visible = [e for e in candidates if e["date"].startswith(initial_month)]
            assert_that(bool(picks_visible), "No dated Top Picks found in current or adjacent month")
            assert_that(all(page.locator(".fc-list-event").filter(has_text=e["title"]).count() >= 1 for e in picks_visible),
                        "Top Picks filter omits a dated featured event")
            checks.append("Top Picks filter matches actual featured event dates")

            page.locator("#search").fill(picks_visible[0]["title"])
            page.wait_for_timeout(150)
            assert_that(page.locator(".fc-list-event").count() >= 1 and all(picks_visible[0]["title"] in x for x in page.locator(".fc-list-event-title").all_text_contents()),
                        "Search did not isolate an exact featured event")
            page.locator("#search").fill("")
            page.get_by_role("button", name="All", exact=True).click()
            page.get_by_role("button", name="Calendar", exact=True).click()
            page.locator(".fc-daygrid").wait_for(timeout=12000)
            checks.append("Live search, filter reset, month/list switching")

            date_buckets = {}
            for event in data["events"]:
                dates = {s["date"] for s in event.get("sessions", [])} or {event["date"]}
                if event.get("kind") == "flexible" and event.get("range_start"):
                    start = date.fromisoformat(event["range_start"])
                    end = date.fromisoformat(event["range_end"])
                    dates.update((start + timedelta(days=i)).isoformat() for i in range((end-start).days+1))
                if event.get("reminder_date"):
                    dates.add(event["reminder_date"])
                for day in dates:
                    if day and day[:7] == initial_month:
                        date_buckets.setdefault(day, []).append(event)
            assert_that(bool(date_buckets), "No source events found in issue's first month")
            target_date, corresponding = max(date_buckets.items(), key=lambda x: len(x[1]))
            page.locator(f'.fc-daygrid-day[data-date="{target_date}"]').click()
            assert_that(page.locator("#day-heading").inner_text(),
                        "Date drill-down heading not present")
            assert_that(page.locator("#day-events .event-card").count() == len(corresponding),
                        "Selected date did not show all corresponding event details")
            assert_that(page.locator("#day-events .event-card a[href^='https://']").count() == len(corresponding),
                        "Date drill-down missing official event links")
            checks.append("Clicking day opens event cards with official organizer links")
            expected_ics = [e for e in corresponding if e.get("ical_url") and len(e.get("sessions", [])) <= 1]
            buttons = page.locator("#day-events .event-ical-link")
            assert_that(buttons.count() == len(expected_ics),
                        "Dated event cards missing individual calendar download links")
            if expected_ics:
                path = buttons.first.get_attribute("href")
                assert_that(path.startswith("./calendar-events/") and path.endswith(".ics"),
                            "Unsafe or missing single-event iCal path")
                download_url = "https://fixingman.github.io/stockholm-guide/" + path[2:]
                event_response = page.request.get(download_url, timeout=20000)
                assert_that(event_response.status == 200, "Individual event iCal download unavailable")
                assert_that(event_response.body().count(b"BEGIN:VEVENT") == 1,
                            "Single-event download must not add the entire calendar")
            checks.append("Per-event .ics links return single verified event imports")
            known_intervals = [e for e in data["events"] if e.get("single_event_end")]
            if known_intervals:
                interval = known_intervals[0]
                ics = page.request.get(
                    "https://fixingman.github.io/stockholm-guide/" + interval["ical_url"][2:],
                    timeout=20000)
                assert_that(ics.status == 200, "Known-interval event .ics unavailable")
                assert_that(b"DTEND:" in ics.body(), "Individual event omitted confirmed end time")
                subscription = page.request.get(feed_url, timeout=20000)
                assert_that(subscription.status == 200, "Subscription feed unavailable")
                assert_that(subscription.body().count(b"BEGIN:VEVENT") >= 1,
                            "Subscription feed unexpectedly empty")
                checks.append("Single-event imports include verified end time; subscription feed remains available")

            # A chosen EXHIBITION visit becomes one personal free all-day
            # reminder, not a multi-week block in the subscription feed.
            visitable = next((e for e in data["events"]
                              if e.get("visit_window") and e["kind"] == "flexible"), None)
            assert_that(visitable is not None, "No verified exhibition visit window surfaced")
            unfolded = feed_bytes.decode("utf-8").replace("\r\n ", "")
            for block in unfolded.split("BEGIN:VEVENT")[1:]:
                starts = [x.split(":")[1] for x in block.splitlines() if x.startswith("DTSTART;VALUE=DATE:")]
                if starts:
                    ends = [x.split(":")[1] for x in block.splitlines() if x.startswith("DTEND;VALUE=DATE:")]
                    assert_that(len(ends) == 1 and date.fromisoformat(ends[0]) - date.fromisoformat(starts[0]) == timedelta(days=1),
                                "Subscription contains a multi-day all-day block")
                    assert_that("TRANSP:TRANSPARENT" in block, "All-day reminder blocks availability")
            card = page.locator("#flexible-events .event-card").filter(
                has_text=visitable["title"]).first
            assert_that(card.count() == 1, "Verified exhibition card missing")
            card.locator("summary").filter(has_text="Choose a visit date").click()
            date_input = card.locator("input.visit-date")
            assert_that(date_input.get_attribute("min") == visitable["visit_window"]["start"],
                        "Personal visit picker lost verified start boundary")
            assert_that(date_input.get_attribute("max") == visitable["visit_window"]["end"],
                        "Personal visit picker lost verified end boundary")
            chosen = visitable["visit_window"]["start"]
            date_input.fill(chosen)
            with page.expect_download(timeout=15000) as download_info:
                card.get_by_role("button", name="Add chosen day (.ics)").click()
            download = download_info.value
            imported = Path(download.path()).read_bytes()
            start_day = date.fromisoformat(chosen)
            next_day = start_day + timedelta(days=1)
            assert_that(
                ("DTSTART;VALUE=DATE:" + start_day.strftime("%Y%m%d")).encode() in imported,
                "Personal import missing selected day")
            assert_that(
                ("DTEND;VALUE=DATE:" + next_day.strftime("%Y%m%d")).encode() in imported,
                "Personal import unexpectedly spans multiple days")
            assert_that(b"TRANSP:TRANSPARENT" in imported,
                        "Personal visit reminder blocks the reader's availability")
            assert_that(b"BEGIN:VEVENT" in imported and b"END:VCALENDAR" in imported,
                        "Personal visit calendar file malformed")
            checks.append("Chosen exhibition visit downloads as one free all-day reminder; no multi-day subscription blocks")

            # Exercise multi-session selection with an IN-BROWSER fixture, not
            # a fabricated event published to the actual public feed.
            synthetic = browser.new_page(viewport={"width": 1180, "height": 880})
            try:
                first = next(e for e in data["events"] if e["kind"] == "event")
                second_date = (date.fromisoformat(first["date"]) + timedelta(days=1)).isoformat()
                first_utc = first["date"].replace("-", "") + "T180000Z"
                second_utc = second_date.replace("-", "") + "T180000Z"
                def fixture_page(route):
                    response = route.fetch()
                    html = response.text()
                    match = re.search(
                        r'(<script id="calendar-data" type="application/json">)(.*?)(</script>)',
                        html, re.S)
                    assert_that(match is not None, "Cannot inject ephemeral session fixture")
                    payload = json.loads(match.group(2))
                    candidate = next(e for e in payload["events"] if e["id"] == first["id"])
                    candidate["sessions"] = [
                        {"date": first["date"], "time": "19:00",
                         "start_utc": first_utc, "end_utc": None, "label": "Session one"},
                        {"date": second_date, "time": "19:00",
                         "start_utc": second_utc,
                         "end_utc": second_date.replace("-", "") + "T200000Z",
                         "label": "Session two"}
                    ]
                    safe_blob = json.dumps(payload).replace("<", "\\u003c")
                    replaced = html[:match.start(2)] + safe_blob + html[match.end(2):]
                    route.fulfill(response=response, body=replaced)
                synthetic.route(URL, fixture_page)
                synthetic.goto(URL, wait_until="domcontentloaded", timeout=45000)
                synthetic.locator(".fc-daygrid").wait_for(timeout=30000)
                synthetic.locator(f'.fc-daygrid-day[data-date="{second_date}"]').click()
                session_card = synthetic.locator("#day-events .event-card").filter(
                    has_text=first["title"]).first
                assert_that(session_card.count() == 1, "Second session date not discoverable")
                session_card.locator("summary").filter(has_text="Choose a session").click()
                session_card.locator("select.session-select").select_option("1")
                with synthetic.expect_download(timeout=15000) as download_info:
                    session_card.get_by_role("button", name="Add selected session (.ics)").click()
                imported_session = Path(download_info.value.path()).read_bytes()
                assert_that(("DTSTART:" + second_utc).encode() in imported_session,
                            "Selected session did not retain precise start")
                assert_that(
                    ("DTEND:" + second_date.replace("-", "") + "T200000Z").encode() in imported_session,
                    "Selected session did not retain verified end")
                checks.append("Synthetic multi-session choice picks actual selected time interval")
            finally:
                synthetic.close()

            # Far-future exhibition closures remain discoverable on the WEBSITE
            # without being emitted as subscribed iCal VEVENTs.
            future_closings = data.get("future_closings", [])
            assert_that(len(future_closings) >= 2, "Long-running exhibition closings missing")
            chosen_closing = next(
                (c for c in future_closings if c["date"] > data["window_end"]), None)
            assert_that(chosen_closing is not None, "All exhibition endings cut off at issue boundary")
            assert_that(
                chosen_closing["date"].replace("-", "").encode() not in feed_bytes,
                "Future exhibition closure polluted subscribed calendar feed")
            future_buttons = page.locator("#later-closing-list .later-closing-link")
            assert_that(future_buttons.count() == len(future_closings),
                        "Website is missing future exhibition closing links")
            assert_that(future_buttons.first.locator(".later-closing-date").count() == 1,
                        "Future closing date is not visually distinguished from the event title")
            # Require readable text contrast against the actual rendered label.
            colors = page.evaluate("""() => {
              const el = document.querySelector('.later-closing-date');
              const css = getComputedStyle(el);
              const root = getComputedStyle(document.documentElement);
              return {fg: css.color, bg: css.backgroundColor,
                      token: root.getPropertyValue('--expiry-ink').trim()};
            }""")
            def lightness(rgb):
                parts = [int(x) / 255 for x in re.findall(r"\d+", rgb)[:3]]
                linear = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4
                          for x in parts]
                return sum(x * w for x, w in zip(linear, (0.2126, 0.7152, 0.0722)))
            a, b = lightness(colors["fg"]), lightness(colors["bg"])
            contrast = (max(a, b) + 0.05) / (min(a, b) + 0.05)
            assert_that(contrast >= 4.5,
                        f"Exhibition closing date text contrast too low: {contrast:.2f}:1")
            assert_that(colors["token"] and colors["fg"] != "rgb(100, 96, 90)",
                        "Closing dates inherited muted text instead of semantic expiry token")
            page.get_by_role(
                "button", name="Jump to exhibition closing: " + chosen_closing["title"], exact=False
            ).click()
            assert_that(
                chosen_closing["date"] in page.locator(
                    ".fc-daygrid-day.fc-day-today").get_attribute("data-date")
                if page.locator(".fc-daygrid-day.fc-day-today").count() and
                   page.locator(".fc-daygrid-day.fc-day-today").get_attribute("data-date") == chosen_closing["date"]
                else page.locator(
                    f'.fc-daygrid-day[data-date="{chosen_closing["date"]}"]').count() == 1,
                "Future closing day not navigable in calendar")
            assert_that(
                page.locator("#day-events .event-card").filter(
                    has_text=chosen_closing["title"]).count() == 1,
                "Closing date drilldown did not show original exhibition")
            assert_that(
                page.locator("#day-events").get_by_text("CLOSING DAY").count() >= 1,
                "Closing day lacks clear website-only label")
            assert_that(
                page.locator(
                    f'.fc-daygrid-day[data-date="{chosen_closing["date"]}"] .fc-expiry'
                ).count() >= 1,
                "Far-future closing pin is still using muted default calendar colors")
            assert_that(
                page.locator("#day-events .event-card .when.closing-date").count() >= 1,
                "Selected closing-day card is missing high-contrast date styling")

            checks.append("Far-future exhibition end date appears in website and jump-to-day, not subscription feed")
            # Preserve screenshot/context in the regular issue month.
            page.reload(wait_until="domcontentloaded", timeout=45000)
            page.locator(".fc-daygrid").wait_for(timeout=30000)

            page.screenshot(path="live-calendar-desktop.png", full_page=True)
            mobile = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=1)
            mobile.on("pageerror", lambda error: errors.append(str(error)))
            r = mobile.goto(URL, wait_until="domcontentloaded", timeout=45000)
            assert_that(r and r.status == 200, "Mobile page did not load")
            mobile.locator(".fc-daygrid").wait_for(timeout=30000)
            mobile.wait_for_timeout(500)
            days = mobile.locator(".fc-col-header-cell")
            assert_that(days.count() == 7, f"Mobile calendar has {days.count()} day columns, not 7")
            left, right = days.first.bounding_box(), days.last.bounding_box()
            assert_that(left and right and left["x"] >= -2 and right["x"] + right["width"] <= 393,
                        "Weekday columns clipped at mobile width")
            assert_that(mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 3"),
                        "Horizontal overflow on 390px phone viewport")
            assert_that(mobile.locator(".fc-daygrid-event").count() >= 1,
                        "Mobile month grid hides all event indicators")
            assert_that(not errors, f"Unexpected JS errors: {errors[:4]}")
            mobile.screenshot(path="live-calendar-mobile.png", full_page=True)
            checks.append("390px mobile: seven weekdays, event markers, no horizontal overflow, no JS exceptions")

            # Confirm flexible exhibitions are distinguishable from dated sessions.
            flexible = [e for e in data["events"] if e["kind"] == "flexible"]
            nondated = [e for e in data["events"] if e["kind"] != "event"]
            assert_that(all(e["date"] is None for e in flexible), "Flexible date incorrectly has a session pin")
            assert_that(mobile.locator("#flexible-events .event-card").count() == len(nondated),
                        "Flexible and last-chance experiences not displayed")
            checks.append("Flexible exhibitions separated from dated sessions")
        except Exception as exc:
            failures.append(str(exc))
        finally:
            browser.close()
    outcome = {"site": URL, "expected_issue": EXPECTED["issue_number"],
               "passed": not failures, "checks": checks, "failures": failures,
               "javascript_errors": errors}
    REPORT.write_text(json.dumps(outcome, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(outcome, ensure_ascii=False, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(run())
