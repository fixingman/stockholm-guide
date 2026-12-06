import asyncio,json,re,datetime
from pathlib import Path
from playwright.async_api import async_playwright
out=Path("research/browser-evidence-007");out.mkdir(parents=True,exist_ok=True)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
async def record(p):
    return {"at":now(),"url":p.url,"title":await p.title(),"text":(await p.locator("body").inner_text())[:95000],"links":await p.locator("a[href]").evaluate_all("(a)=>a.map(x=>({url:x.href,text:x.innerText.trim().slice(0,350)})).filter(x=>x.text).slice(0,2000)")}
async def crawl(browser,key,urls,scroll=False,paginate=False,expand=False):
    data=[]
    page=await browser.new_page()
    for url in urls:
        try:
            resp=await page.goto(url,wait_until="domcontentloaded",timeout=35000)
            await page.wait_for_timeout(2000)
            if scroll:
                last=-1
                for _ in range(12):
                    await page.evaluate("window.scrollTo(0,document.body.scrollHeight)")
                    await page.wait_for_timeout(700)
                    count=await page.locator("a[href]").count()
                    if count==last:break
                    last=count
            if expand:
                for _ in range(30):
                    b=page.get_by_role("button",name=re.compile(r"^(Visa fler|Ladda fler|Show more|Load more)$",re.I)).first
                    if not await b.is_visible():break
                    prev=len(await page.locator("body").inner_text())
                    try:await b.click(timeout=2000)
                    except Exception:break
                    await page.wait_for_timeout(500)
                    if len(await page.locator("body").inner_text())==prev:break
            data.append({"requested":url,"status":resp.status if resp else None,**await record(page)})
            if paginate:
                for _ in range(40):
                    text=data[-1]["text"]
                    if re.search(r"\b(?:20|21|22|23|24)\s*(?:december|dec\.?)\s*2026",text,re.I):break
                    n=page.locator('a[rel="next"]').first
                    if not await n.is_visible():n=page.get_by_role("link",name=re.compile(r"^(Nästa|Next|Nästa sida|Next page)$",re.I)).first
                    if not await n.is_visible():
                        data[-1]["pagination_stop"]="no visible next link";break
                    old=page.url
                    await n.click(timeout=8000)
                    await page.wait_for_timeout(800)
                    if page.url==old:break
                    data.append(await record(page))
        except Exception as e:data.append({"requested":url,"at":now(),"error":str(e)[:800]})
    await page.close()
    (out/(key+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2))
async def main():
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        jobs=[["priority-luma-details",["https://luma.com/v7drxqv3","https://luma.com/ewwmoqfd","https://luma.com/mn4qdvnk","https://luma.com/ral7pspc","https://luma.com/yf0l5b38","https://luma.com/openai-stockholm-ai-showcase","https://luma.com/ty368rln","https://www.graffitisthlm.se/"],False,False,False],["priority-luma-indexes",["https://luma.com/stockholm","https://luma.com/discover/stockholm/arts","https://luma.com/discover/stockholm/tech","https://luma.com/stockholmdesign"],False,False,False],["priority-startskott",["https://startskott.com/vad-hander-i-stockholm","https://startskott.com/event-stockholm-nasta-vecka","https://startskott.com/vecka/2026-v50","https://startskott.com/vecka/2026-v51","https://www.nobelprize.org/events/nobel-week-dialogue/stockholm-2026/"],False,False,False],["priority-frim",["https://frim-stockholm.se/en/events","https://khimaira.se/","https://khimaira.se/kontakt.html","https://makadam.info/home_sv/","https://frim-stockholm.se/en/events/anna-lindal-plays-hans-otte","https://frim-stockholm.se/en/events/hjulkonsert","https://frim-stockholm.se/en/events/skogen","https://frim-stockholm.se/en/events/makadam","https://frim-stockholm.se/en/events/pelle-westlin-and-tvarvagen","https://frim-stockholm.se/en/events/carl-boson"],False,False,False]]
        sem=asyncio.Semaphore(4)
        async def task(j):
            async with sem:await crawl(browser,*j)
        await asyncio.gather(*(task(j) for j in jobs))
        await browser.close()
asyncio.run(main())
