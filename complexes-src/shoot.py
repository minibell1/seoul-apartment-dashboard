import sys, asyncio, json
from playwright.async_api import async_playwright
async def main(html, prefix):
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        out = {}
        for name, vp, mobile in [("d", {"width":1440,"height":1000}, False), ("m", {"width":390,"height":844}, True)]:
            ctx = await b.new_context(viewport=vp, device_scale_factor=2 if mobile else 1, is_mobile=mobile, has_touch=mobile)
            pg = await ctx.new_page(); errs = []
            pg.on("console", lambda m: errs.append(m.text) if m.type=="error" else None)
            pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
            await pg.goto("file://"+html); await pg.wait_for_timeout(600)
            await pg.screenshot(path=f"screens/{prefix}{name}_01_full.png", full_page=True)
            await pg.screenshot(path=f"screens/{prefix}{name}_02_first.png")
            out[name] = {"errors": errs, "scrollW": await pg.evaluate("document.documentElement.scrollWidth"), "font": await pg.evaluate("document.fonts.check('16px \"Pretendard Variable\"')")}
            await ctx.close()
        await b.close(); print(json.dumps(out, ensure_ascii=False))
asyncio.run(main(sys.argv[1], sys.argv[2]))
