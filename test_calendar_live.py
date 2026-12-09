#!/usr/bin/env python3
"""Exercise the actual discovery website and read-only feed with Chromium.
CALENDAR_TEST_URL optionally points at a locally rendered candidate for PR checks.
No email or private records.
"""
import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright
from calendar_release_check import validate_calendar
from calendar_source import selected_source
from calendar_ical import subscription_counts, subscription_events

URL = os.environ.get("CALENDAR_TEST_URL", "https://fixingman.github.io/stockholm-guide/calendar.html")
EXPECTED = json.loads(selected_source().read_text(encoding="utf-8"))
REPORT = Path("live-calendar-test-report.json")


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def cards(page):
    return page.locator("#day-events .event-card, #flexible-events .event-card")


def click(page, name):
    page.get_by_role("button", name=name, exact=True).click()


def date_matches(e, day, future):
    return (e.get("date") == day or e.get("reminder_date") == day
            or any(s["date"] == day for s in e.get("sessions", []))
            or (e["kind"] == "flexible" and e.get("range_start") and e["range_start"] <= day <= e["range_end"])
            or any(not c["archive"] and c["origin_event_id"] == e["id"] and c["date"] == day for c in future))


def run():
    checks, failures, errors = [], [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1180, "height": 880}, device_scale_factor=1, accept_downloads=True)
            page.on("pageerror", lambda error: errors.append(str(error)))
            data = None
            for _ in range(7):
                response = page.goto(URL, wait_until="domcontentloaded", timeout=45000)
                if response and response.status == 200:
                    try:
                        data = json.loads(page.locator("#calendar-data").text_content(timeout=15000))
                    except Exception:
                        data = None
                    if data and all(data.get(k) == EXPECTED.get(k) for k in ("issue_number", "published_at", "date_range")):
                        break
                time.sleep(3)
            check(response and response.status == 200 and data is not None, "Current calendar unavailable")
            check(data["issue_number"] == EXPECTED["issue_number"], "Stale public edition")
            check(data["event_count"] == len(data["events"]), "Incorrect event count")
            check(all(e["url"].startswith("https://") for e in data["events"]), "Unsafe organizer links")
            check(not any(e["section"] == "unavailable" for e in data["events"]), "Unavailable entry presented as bookable")
            feed = page.request.get(urljoin(URL, "calendar.ics"), timeout=20000, headers={"Cache-Control": "no-cache"})
            check(feed.status == 200, "Subscription unavailable")
            feed_bytes = feed.body()
            check(not validate_calendar(EXPECTED, data, feed_bytes), "Canonical website and subscription disagree")
            check(feed_bytes.startswith(b"BEGIN:VCALENDAR\r\n"), "Invalid iCalendar feed")
            counts = subscription_counts(data["events"], data.get("subscription_closings", []), publication_date=data["published_at"][:10])
            check(feed_bytes.count(b"BEGIN:VEVENT") == counts["timed_sessions"] + counts["all_day_reminders"], "Wrong subscription counts")
            timed = [e for e in subscription_events(data["events"], data.get("subscription_closings", []), publication_date=data["published_at"][:10]) if e["kind"] == "event"]
            check(all(e["section"] in ("top3", "new_discoveries") for e in timed), "Non-curated timed marker in subscription")
            check(len(timed) == len({(e["url"], e["title"]) for e in timed}), "Repeated session clutter in subscription")
            check(len(timed) <= sum(e["section"] in ("top3", "new_discoveries") and e["kind"] == "event" for e in data["events"]), "Subscription timed count exceeds editorial picks")
            for block in feed_bytes.decode().replace("\r\n ", "").split("BEGIN:VEVENT")[1:]:
                starts = [x.split(":")[1] for x in block.splitlines() if x.startswith("DTSTART;VALUE=DATE:")]
                if starts:
                    ends = [x.split(":")[1] for x in block.splitlines() if x.startswith("DTEND;VALUE=DATE:")]
                    check(len(ends) == 1 and date.fromisoformat(ends[0]) - date.fromisoformat(starts[0]) == timedelta(days=1), "Multi-day subscription block")
                    check("TRANSP:TRANSPARENT" in block, "All-day reminder blocks availability")
                else:
                    from datetime import datetime
                    start = next(x.split(":")[1] for x in block.splitlines() if x.startswith("DTSTART:"))
                    end = next(x.split(":")[1] for x in block.splitlines() if x.startswith("DTEND:"))
                    check(datetime.strptime(end, "%Y%m%dT%H%M%SZ") - datetime.strptime(start, "%Y%m%dT%H%M%SZ") == timedelta(minutes=15), "Timed subscription marker is not 15 minutes")
                    check("TRANSP:TRANSPARENT" in block, "Timed marker blocks availability")
                    check("Actual start:" in block and "15-minute discovery marker" in block, "Actual timing missing from marker details")
            check(len(set(x for x in feed_bytes.decode().replace("\\r\\n ", "").splitlines() if x.startswith("UID:"))) == feed_bytes.count(b"BEGIN:VEVENT"), "Duplicate subscription UIDs")
            checks.append("All canonical experiences and selective planning subscription verified")

            page.locator("#results-summary").wait_for()
            page.wait_for_function("document.querySelector('#results-summary').textContent.length > 0")
            check(page.get_by_role("button", name="Browse", exact=True).get_attribute("aria-pressed") == "true", "Browse is not the default")
            check(page.locator("#calendar-overview").is_hidden(), "Calendar obscures discovery by default")
            check(not page.locator("#subscription-settings").get_attribute("open"), "Subscription setup dominates discovery")
            check(page.locator(".masthead .subscription-jump").is_visible() and page.locator(".toolbar .subscription-jump").count() == 0, "Subscription action must be separate from search")
            check(page.locator(".masthead .subscription-jump").bounding_box()["height"] >= 40, "Subscription action too small")
            check(page.locator('link[href="./calendar.css"]').count() == 1, "Missing stylesheet")
            click(page, "All dates")
            check(cards(page).count() == len(data["events"]), "All dates must reveal every canonical experience once")
            check(page.get_by_text("ALSO DISCOVERED", exact=True).count() == 0, "Redundant source badge clutters cards")
            free = next((e for e in data["events"] if e.get("price") == "Free" and e.get("booking") == "Free entry; no registration required"), None)
            if free:
                sample = cards(page).filter(has_text=free["title"]).first
                check(sample.locator(".price").inner_text() == "Free" and sample.locator(".booking").inner_text() == "No registration required", "Duplicate free-entry copy")
            check(page.locator(".event-card .official-link").count() == len(data["events"]), "Event actions lost")
            check(page.locator("#results-summary").inner_text().startswith(str(len(data["events"])) + " "), "Wrong result count")
            click(page, "Top picks")
            picks = [e for e in data["events"] if e["section"] == "top3"]
            check(cards(page).count() == len(picks) == 3, "Top Picks filter does not expose all three cards")
            check(all(cards(page).filter(has_text=e["title"]).count() == 1 for e in picks), "Featured cards missing")
            page.locator("#search").fill(picks[0]["title"])
            check(cards(page).count() == 1, "Search and category filter are not combined")
            check("Top picks" in page.locator("#results-summary").inner_text() and "Search:" in page.locator("#results-summary").inner_text(), "Applied filters not visible")
            click(page, "Calendar")
            page.locator(".fc-daygrid").wait_for(timeout=30000)
            check(cards(page).count() == 1, "View switch discarded search or filter")
            click(page, "Browse")
            check(cards(page).count() == 1 and page.locator("#calendar-overview").is_hidden(), "Browse switch lost context")
            page.locator("#search").fill("no-such-experience-xyz")
            check(cards(page).count() == 0 and page.locator("#day-events").get_by_text("No matching events.", exact=False).is_visible(), "No-result recovery missing")
            click(page, "Reset")
            check(page.locator("#search").input_value() == "" and page.get_by_role("button", name="All", exact=True).get_attribute("aria-pressed") == "true", "Reset did not clear filters")
            browser_today = page.evaluate('new Intl.DateTimeFormat("sv-SE", {timeZone:"Europe/Stockholm",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date())')
            click(page, "Today")
            check(page.locator("#browse-date").input_value() == browser_today, "Today shortcut does not select Stockholm today")
            click(page, "This weekend")
            check("This weekend" in page.locator("#results-summary").inner_text(), "Weekend shortcut lost visible scope")
            checks.append("Default browse, exact event coverage, visible filter scope, search, reset, date shortcuts and persistent view state")

            click(page, "All dates")
            click(page, "Ongoing")
            flexible = [e for e in data["events"] if e["kind"] != "event"]
            check(cards(page).count() == len(flexible), "Ongoing discovery filter loses experiences")
            visitable = next((e for e in flexible if e.get("visit_window")), None)
            if visitable:
                card = cards(page).filter(has_text=visitable["title"]).first
                card.locator("summary").filter(has_text="Choose a visit date").click()
                picker = card.locator("input.visit-date")
                check(picker.get_attribute("min") == visitable["visit_window"]["start"] and picker.get_attribute("max") == visitable["visit_window"]["end"], "Visit boundaries lost")
                chosen = visitable["visit_window"]["start"]
                picker.fill(chosen)
                with page.expect_download(timeout=15000) as info:
                    card.get_by_role("button", name="Add chosen day (.ics)").click()
                raw = Path(info.value.path()).read_bytes()
                check(("DTSTART;VALUE=DATE:" + chosen.replace("-", "")).encode() in raw and b"TRANSP:TRANSPARENT" in raw, "Visit reminder download incorrect")
            click(page, "Last chance")
            check(cards(page).count() == sum(bool(e["last_chance"]) for e in data["events"]), "Last-chance filter loses entries")
            click(page, "All")
            checks.append("Ongoing and last-chance discovery, individual visit reminder retained")

            click(page, "Calendar")
            page.locator(".fc-daygrid").wait_for(timeout=30000)
            target = next(e["date"] for e in data["events"] if e.get("date") and data["window_start"] <= e["date"] <= data["window_end"])
            page.locator("#browse-date").fill(target)
            page.locator("#browse-date").dispatch_event("change")
            day_button = page.locator(f'.fc-daygrid-day[data-date="{target}"] .fc-daygrid-day-number')
            day_button.click()
            expected_rows = [e for e in data["events"] if date_matches(e, target, data.get("future_closings", []))]
            archive_rows = [c for c in data.get("future_closings", []) if c["archive"] and c["date"] == target]
            check(cards(page).count() == len(expected_rows) + len(archive_rows), "Calendar day does not update the same cards")
            check(day_button.get_attribute("aria-pressed") == "true", "Selected day not apparent")
            check(page.locator("#browse-date").input_value() == target, "Date control not synchronized")
            check(page.locator("#calendar-overview").bounding_box()["x"] < page.locator("#discovery-results").bounding_box()["x"], "Desktop date overview and results are not adjacent")
            click(page, "Browse")
            check(page.locator("#browse-date").input_value() == target and cards(page).count() == len(expected_rows) + len(archive_rows), "Selected day lost when switching views")
            click(page, "All dates")
            timed = next((e for e in data["events"] if e.get("ical_url") and len(e.get("sessions", [])) <= 1), None)
            if timed:
                link = cards(page).filter(has_text=timed["title"]).first.locator(".event-ical-link")
                href = link.get_attribute("href")
                response = page.request.get(urljoin(URL, href), timeout=20000)
                check(response.status == 200 and response.body().count(b"BEGIN:VEVENT") == 1, "Individual event file unavailable or not single-event")
                if timed.get("single_event_end"):
                    check(b"DTEND:" in response.body(), "Individual event lost verified end time")
            multi = next((e for e in data["events"] if len(e.get("sessions", [])) > 1), None)
            if multi:
                card = cards(page).filter(has_text=multi["title"]).first
                card.locator("summary").filter(has_text="Choose a session").click()
                card.locator(".session-select").select_option("1")
                with page.expect_download(timeout=15000) as info:
                    card.get_by_role("button", name="Add selected session (.ics)").click()
                raw = Path(info.value.path()).read_bytes()
                chosen = multi["sessions"][1]
                check(("DTSTART:" + chosen["start_utc"]).encode() in raw, "Wrong selected session")
                if chosen.get("end_utc"):
                    check(("DTEND:" + chosen["end_utc"]).encode() in raw, "Selected session lost confirmed end")
            checks.append("Calendar date synchronization, adjacent desktop results and real per-event/session downloads")

            future = [c for c in data.get("future_closings", []) if c["date"] > data["window_end"]]
            if future:
                chosen = next((c for c in future if not c["archive"]), future[0])
                click(page, "Calendar")
                page.get_by_role("button", name="Jump to exhibition closing: " + chosen["title"], exact=False).first.click()
                check(cards(page).filter(has_text=chosen["title"]).count() == 1, "Future closing detail not discoverable")
                check(page.locator("#browse-date").input_value() == chosen["date"], "Closing jump lost date")
                check(page.locator("#day-events").get_by_text("CLOSING DAY", exact=True).count() >= 1, "Closing label missing")
                check(page.locator(f'.fc-daygrid-day[data-date="{chosen["date"]}"] .fc-expiry').count() >= 1, "Closing pin lost expiry styling")
                color = page.evaluate("""() => {
                    const el=document.querySelector('.later-closing-date'), s=getComputedStyle(el);
                    return [s.color,s.backgroundColor];
                }""")
                import re
                def luminance(rgb):
                    vals=[int(x)/255 for x in re.findall(r"\d+",rgb)[:3]]
                    return sum((x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4)*w for x,w in zip(vals,(.2126,.7152,.0722)))
                a,b=map(luminance,color)
                check((max(a,b)+.05)/(min(a,b)+.05)>=4.5, "Closing date contrast too low")
                checks.append("Future closing navigation and readable expiry styling")

            page.locator(".subscription-jump").click()
            check(page.locator("#subscription-settings").get_attribute("open") is not None, "Subscribe link did not open settings")
            check(page.get_by_role("link", name="Subscribe to calendar").get_attribute("href").startswith("webcal://"), "Subscription URL changed")
            check(page.get_by_role("button", name="Copy feed URL").is_visible(), "Copy feed control missing")
            click(page, "Browse")
            click(page, "All dates")
            page.evaluate("window.scrollTo(0, 0)")
            page.screenshot(path="live-calendar-desktop.png", full_page=False)

            mobile = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=1)
            mobile.on("pageerror", lambda error: errors.append(str(error)))
            response = mobile.goto(URL, wait_until="domcontentloaded", timeout=45000)
            check(response and response.status == 200, "Mobile site unavailable")
            mobile.wait_for_function("document.querySelector('#results-summary').textContent.length > 0")
            check(mobile.locator("#calendar-overview").is_hidden(), "Mobile default should show discovery cards")
            check(mobile.locator(".masthead .subscription-jump").is_visible(), "Prominent mobile subscription action missing")
            click(mobile, "All dates")
            check(cards(mobile).count() == len(data["events"]), "Mobile list lost experiences")
            mobile.evaluate("window.scrollTo(0, 1000)")
            mobile.wait_for_timeout(200)
            box = mobile.locator("#discovery-controls").bounding_box()
            check(box and -1 <= box["y"] <= 3 and box["height"] < 300, "Mobile controls are not compact and persistent")
            click(mobile, "Top picks")
            check(cards(mobile).count() == 3, "Mobile filters do not update results")
            first = cards(mobile).first.bounding_box()
            controls = mobile.locator("#discovery-controls").bounding_box()
            check(first and controls and first["y"] >= controls["y"] + controls["height"] - 3 and first["y"] < 844, "Filtered results remain offscreen after refinement")
            click(mobile, "All")
            click(mobile, "Calendar")
            mobile.locator(".fc-daygrid").wait_for(timeout=30000)
            mobile.wait_for_timeout(200)
            days = mobile.locator(".fc-col-header-cell")
            check(days.count() == 7, "Missing weekday columns")
            left, right = days.first.bounding_box(), days.last.bounding_box()
            check(left and right and left["x"] >= -2 and right["x"] + right["width"] <= 393, "Mobile weekday columns clipped")
            overflow = mobile.evaluate("""() => ({width: innerWidth, scroll: document.documentElement.scrollWidth,
                offenders: [...document.querySelectorAll('body *')].filter(e => {
                  const r=e.getBoundingClientRect();
                  return r.width && r.right > innerWidth+3;
                }).slice(0,12).map(e => ({tag:e.tagName, cls:e.getAttribute('class'), right:Math.round(e.getBoundingClientRect().right), position:getComputedStyle(e).position, offsetParent:e.offsetParent?.className, scrollParent:e.closest('.date-controls,.filter-bar')?.className}))})""")
            check(overflow["scroll"] <= overflow["width"] + 3, "Mobile horizontal overflow: " + json.dumps(overflow))
            mobile.locator("#browse-date").fill(target)
            mobile.locator("#browse-date").dispatch_event("change")
            mobile.locator(f'.fc-daygrid-day[data-date="{target}"] .fc-daygrid-day-number').click()
            click(mobile, "View matching events")
            check(mobile.locator("#day-heading").is_visible() and cards(mobile).count() == len(expected_rows) + len(archive_rows), "Mobile day details not reachable")
            click(mobile, "Browse")
            mobile.evaluate("window.scrollTo(0, 0)")
            mobile.screenshot(path="live-calendar-mobile.png", full_page=False)
            check(not errors, "Browser JavaScript errors: " + str(errors))
            checks.append("Mobile persistent compact controls, accessible calendar dates, one result region, no horizontal overflow")
        except Exception as exc:
            failures.append(str(exc))
        finally:
            browser.close()
    outcome = {"site": URL, "expected_issue": EXPECTED["issue_number"], "passed": not failures,
               "checks": checks, "failures": failures, "javascript_errors": errors}
    REPORT.write_text(json.dumps(outcome, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(outcome, ensure_ascii=False, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(run())
