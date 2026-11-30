import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import pwlaunch as _pwl
import asyncio
from playwright.async_api import async_playwright
URL=_os.environ.get("DASH_URL","file:///workspace/seoul-dashboard/Seoul_Apartment_Dashboard.html")
async def main():
    async with async_playwright() as p:
        b=await _pwl.launch(p)
        for name,vp,mob in [("d",{"width":1440,"height":1000},False),("m",{"width":390,"height":844},True)]:
            ctx=await b.new_context(viewport=vp,is_mobile=mob,has_touch=mob,device_scale_factor=2 if mob else 1,locale="ko-KR",timezone_id="Asia/Seoul")
            await ctx.route("**/*",lambda r: r.abort() if not r.request.url.startswith("file:") else r.continue_())
            pg=await ctx.new_page(); errs=[]
            pg.on("pageerror",lambda e: errs.append(str(e))); pg.on("console",lambda m: errs.append(m.text) if m.type=="error" else None)
            await pg.goto(URL); await pg.wait_for_timeout(800)
            await pg.screenshot(path=f"/tmp/s_{name}_first.png")
            await pg.screenshot(path=f"/tmp/s_{name}_full.png",full_page=True)
            cb=await pg.locator("#chart").bounding_box(); print(name,"chart",cb,"errs",errs)
            fam=await pg.evaluate("document.fonts.check('16px \"Pretendard Variable\"')"); print("font",fam, await pg.evaluate("[...document.fonts].map(f=>f.family+':'+f.status)"))
            await ctx.close()
        await b.close()
asyncio.run(main())
