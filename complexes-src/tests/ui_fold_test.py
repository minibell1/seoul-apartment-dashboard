"""구역 접기/펼치기 토글 검사: 데스크톱·휴대폰, 84·?view=59 보기, localStorage 기억.
사용: python3 tests/ui_fold_test.py <complexes.html 절대경로>"""
import sys, asyncio
from playwright.async_api import async_playwright
HTML = sys.argv[1]
res = []
def ck(n, c, extra=""): res.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + (" " + str(extra) if extra else ""))
KEYS = ["sum", "chart", "deals", "cmp", "ask", "manage"]
DEFAULT_FOLDED = {"cmp", "ask"}
STATE = """()=>{const o={};document.querySelectorAll('[data-foldsec]').forEach(s=>{const k=s.dataset.foldsec;
 const open=s.tagName==='DETAILS'?s.open:!s.classList.contains('folded');
 const body=[...s.children].filter(c=>!c.classList.contains('cardhead')&&!c.classList.contains('ttl')&&c.tagName!=='SUMMARY');
 const vis=body.some(c=>c.getClientRects().length>0);
 o[k]={open, tri:(s.querySelector('.foldtri')||{}).textContent, bodyVisible:vis};});return o;}"""
async def toggle(pg, k):
    if k == "manage":
        await pg.click("#manage summary")
    else:
        await pg.click('.foldbtn[data-fold="%s"]' % k)
    await pg.wait_for_timeout(150)
async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for dev, vp in (("데스크톱", {"width": 1440, "height": 1000}), ("휴대폰", {"width": 390, "height": 844})):
            for view, vl in (("", "84"), ("?view=59", "59")):
                ctx = await b.new_context(viewport=vp); pg = await ctx.new_page(); errs = []
                pg.on("pageerror", lambda e: errs.append(str(e)))
                await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
                tag = "%s %s 보기" % (dev, vl)
                await pg.goto("file://" + HTML + view); await pg.wait_for_timeout(500)
                st = await pg.evaluate(STATE)
                ck("%s: 6개 구역 모두 토글 있음" % tag, sorted(st) == sorted(KEYS), sorted(st))
                ck("%s: 기본 — 평형 비교·호가 기록만 접힘, 나머지 펼침" % tag,
                   all((not st[k]["open"]) == (k in DEFAULT_FOLDED) and st[k]["bodyVisible"] == (k not in DEFAULT_FOLDED) for k in KEYS), st)
                ck("%s: 삼각형 ▾(펼침)/▸(접힘)이 상태와 일치" % tag, all(st[k]["tri"] == ("▸" if k in DEFAULT_FOLDED else "▾") for k in KEYS), {k: st[k]["tri"] for k in KEYS})
                # 각 구역 토글: 접기 → 펼치기
                for k in KEYS:
                    await toggle(pg, k)
                st2 = await pg.evaluate(STATE)
                ck("%s: 토글을 누르면 상태가 반대로 바뀜(6개 모두)" % tag, all(st2[k]["open"] != st[k]["open"] and st2[k]["bodyVisible"] == st2[k]["open"] for k in KEYS), st2)
                for k in KEYS:
                    await toggle(pg, k)
                st3 = await pg.evaluate(STATE)
                ck("%s: 다시 누르면 원래대로" % tag, all(st3[k]["open"] == st[k]["open"] for k in KEYS))
                # localStorage 기억
                await toggle(pg, "ask"); await toggle(pg, "sum")   # 호가 기록 펼침, 단지 요약 접힘
                await pg.reload(); await pg.wait_for_timeout(500)
                st4 = await pg.evaluate(STATE)
                ck("%s: 새로고침 뒤에도 바꾼 상태 유지(호가 기록 펼침·단지 요약 접힘)" % tag, st4["ask"]["open"] and not st4["sum"]["open"], {k: st4[k]["open"] for k in KEYS})
                # 토글 버튼 크기(휴대폰 터치)
                box = await pg.locator('.foldbtn[data-fold="cmp"]').bounding_box()
                ck("%s: 토글 버튼이 누를 만한 크기(≥28px)" % tag, box and box["width"] >= 28 and box["height"] >= 28, box)
                ck("%s: JS 오류 없음" % tag, not errs, errs[:2])
                await ctx.close()
        await b.close()
asyncio.run(run())
f = [n for n, ok in res if not ok]
print("RESULT %d / %d" % (len(res) - len(f), len(res)))
sys.exit(1 if f else 0)
