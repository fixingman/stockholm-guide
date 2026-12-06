#!/usr/bin/env python3
"""Browser-based email resilience QA: desktop/mobile, dark mode, blocked images.

Chromium is a PROXY for browser behavior, NOT a Gmail/Apple Mail renderer.
No emails are sent. Screenshots are saved only as GitHub CI artifacts.
"""
import argparse
import json
from pathlib import Path

from delivery_guard import EmailStructure, html_digest


def inspect_static(html):
    parser=EmailStructure()
    parser.feed(html)
    errors=[]
    required = ["Top 3 picks", "New discoveries", "Worth reconsidering"]
    allowed = (required, required + ["Unavailable / sold out"])
    if html.count("<h1 ") != 1 or html.count("<h2 ") != len(parser.sections):
        errors.append("Missing one H1 or inconsistent H2 section headings")
    if "prefers-color-scheme: dark" not in html:
        errors.append("No progressive dark-mode styles")
    if 'name="viewport"' not in html:
        errors.append("Missing mobile viewport")
    if 'class="event-card-link"' not in html:
        errors.append("Missing clickable event links")
    if not parser.images or any(not i["alt"].strip() for i in parser.images):
        errors.append("Image elements must have meaningful nonempty alt text")
    if "display:none" not in html or "max-height:0" not in html:
        errors.append("Hidden inbox preheader absent")
    if parser.sections not in allowed:
        errors.append("Required section headings missing, duplicated or out of order")
    return {"ok":not errors,"errors":errors,"headings":parser.sections,"image_count":len(parser.images)}


def check_browser(html_file, output):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise RuntimeError("Install playwright and chromium for browser QA") from e
    results=[]
    expected_headings = inspect_static(html_file.read_text())["headings"]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        for width in (320,390,650):
            for scheme in ("light","dark"):
                context=browser.new_context(viewport={"width":width,"height":900},
                                             color_scheme=scheme,device_scale_factor=1)
                page=context.new_page()
                # Abort remote requests: prove legibility when image hosts are blocked.
                page.route("**/*",lambda route: route.abort() if route.request.resource_type=="image" else route.continue_())
                page.goto(html_file.resolve().as_uri(),wait_until="domcontentloaded")
                page.screenshot(path=str(output/f"email-{width}-{scheme}-images-blocked.png"),full_page=True)
                measured=page.evaluate("""() => ({
                  docWidth: document.documentElement.scrollWidth,
                  viewport: window.innerWidth,
                  heading1: document.querySelectorAll('h1').length,
                  heading2: document.querySelectorAll('h2').length,
                  sectionNames: [...document.querySelectorAll('h2.section-heading')].map(h => h.textContent.trim()),
                  visibleEventLinks: [...document.querySelectorAll('a.event-card-link')].every(a => a.getBoundingClientRect().width > 0),
                  imgCount: document.querySelectorAll('img').length,
                  bg: getComputedStyle(document.querySelector('.shell')).backgroundColor
                })""")
                ok=(measured["docWidth"]<=width+2 and measured["heading1"]==1
                    and measured["heading2"]==len(expected_headings)
                    and measured["sectionNames"]==expected_headings and measured["visibleEventLinks"])
                results.append({"width":width,"scheme":scheme,"ok":ok,**measured})
                context.close()
        browser.close()
    return results



def visual_result_ok(measured, viewport_width):
    # Existing Minimal Editorial design: 60px narrow, 76px mobile, 96px desktop.
    minimum = 60 if viewport_width <= 360 else 76 if viewport_width <= 600 else 96
    photos = measured.get("photoDetails", [])
    return (measured.get("photoCount") == 3 and len(photos) == 3
            and measured.get("fallbackCount") == 0 and not measured.get("overflow")
            and all(x.get("complete") is True and x.get("naturalWidth", 0) >= 420
                    and x.get("naturalHeight", 0) >= 230
                    and x.get("width", 0) >= minimum
                    and x.get("height", 0) >= minimum for x in photos))


def check_visual_images(html_file, output):
    """Render the actual release with network images ENABLED.

    This is Chromium visual preflight, not a claim about Gmail's image proxy.
    A broken, blank or missing top photograph fails the release.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Install playwright and chromium for image-enabled QA") from exc
    results=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        for width, scheme in ((390,"light"),(390,"dark"),(650,"light")):
            context=browser.new_context(viewport={"width":width,"height":900},
                                        color_scheme=scheme,device_scale_factor=1)
            page=context.new_page()
            page.goto(html_file.resolve().as_uri(),wait_until="load",timeout=45000)
            try:
                page.wait_for_function("""() => [...document.querySelectorAll('img.top-thumb')]
                    .every(img => img.complete)""",timeout=20000)
            except Exception:
                pass
            measured=page.evaluate("""() => ({
                photoCount: document.querySelectorAll('a.top-thumb-link img.top-thumb').length,
                fallbackCount: document.querySelectorAll('[aria-label="No verified event photo available"]').length,
                photoDetails: [...document.querySelectorAll('a.top-thumb-link img.top-thumb')]
                    .map(img => ({src:img.currentSrc,complete:img.complete,
                        naturalWidth:img.naturalWidth,naturalHeight:img.naturalHeight,
                        width:img.getBoundingClientRect().width,
                        height:img.getBoundingClientRect().height})),
                overflow: document.documentElement.scrollWidth > innerWidth + 2
            })""")
            ok=visual_result_ok(measured, width)
            page.screenshot(path=str(output/f"visual-{width}-{scheme}-images-enabled.png"),full_page=True)
            results.append({"width":width,"scheme":scheme,"ok":ok,**measured})
            context.close()
        browser.close()
    return results


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--html",required=True)
    ap.add_argument("--report",default="email-client-qa.json")
    ap.add_argument("--screenshots",default="email-client-screenshots")
    ap.add_argument("--browser",action="store_true")
    ap.add_argument("--visual",action="store_true",help="Hard release gate: render 3 real, loaded thumbnails with images ENABLED")
    args=ap.parse_args()
    path=Path(args.html)
    static=inspect_static(path.read_text())
    screens=[]
    output=Path(args.screenshots)
    if args.browser or args.visual:
        output.mkdir(parents=True,exist_ok=True)
    if args.browser:
        screens=check_browser(path,output)
    visual=check_visual_images(path,output) if args.visual else []
    result={"html_sha256":html_digest(path.read_text()),"static":static,"browser_scenarios":screens,"visual_scenarios":visual,
            "ok":static["ok"] and all(r["ok"] for r in screens) and all(r["ok"] for r in visual),
            "scope":"Chromium responsive/dark/images-blocked proxy; not actual Gmail or Apple Mail"}
    Path(args.report).write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
    return 0 if result["ok"] else 1


if __name__=="__main__":
    raise SystemExit(main())
