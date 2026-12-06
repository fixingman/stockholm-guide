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
        dates=[(6,8),(9,11),(12,14),(15,17),(18,19)]
        jobs=[
          ("nattljud",["https://nattljud.se/en?from=2026-12-%02d&to=2026-12-%02d"%d for d in dates],False,False,False),
          ("tickster",["https://www.tickster.com/se/sv/events/in/stockholm"],False,True,False),
          ("luma",["https://luma.com/stockholm","https://luma.com/discover/stockholm/arts","https://luma.com/discover/stockholm/tech","https://luma.com/stockholmdesign","https://luma.com/epicenterglobal?k=c","https://luma.com/worldmodels-stockholm?k=c"],True,False,False),
          ("thirdplace",["https://luma.com/ThirdPlaceSTHLM","https://luma.com/sxlpk2ip","https://luma.com/y7l1dua3","https://luma.com/qepmb92x"],True,False,False),
          ("evenemang",["https://www.evenemangstockholm.se/december","https://www.evenemangstockholm.se/kalender"],True,False,True),
          ("meetup",["https://www.meetup.com/find/se--stockholm/"],True,False,True),
          ("ra",["https://ra.co/events/se/stockholm"],True,False,True),
          ("kulturhuset",["https://kulturhusetstadsteatern.se/kalender","https://tix.kulturhusetstadsteatern.se/sv/itix"],True,False,True),
          ("visit",["https://www.visitstockholm.com/events/"],True,False,True),
          ("startskott-originals",["https://luma.com/gwp9qyq8","https://luma.com/mf4jhih9","https://luma.com/v3pe9rgn","https://luma.com/s0b04bwk"],False,False,False)]
        sem=asyncio.Semaphore(3)
        async def task(j):
            async with sem:await crawl(browser,*j)
        await asyncio.gather(*(task(j) for j in jobs))
        await browser.close()
asyncio.run(main())
