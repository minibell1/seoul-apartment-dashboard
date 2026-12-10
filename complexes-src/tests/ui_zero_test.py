"""매물 0건(빈 목록)을 '매물 없음'으로 보여주고, 이전 값을 이어쓰지 않는지 화면에서 확인.
사용: python3 tests/ui_zero_test.py <complexes.html 절대경로>
 - 실제 데이터: 목동 14단지 84, 시범우성 59, 시범현대 59의 최신 읽기가 n=0 → 요약 표에 '매물 없음'
 - 합성 데이터: 이전 날짜에 가격이 있던 단지 뒤에 0건 읽기를 붙여도 이전 가격(20.1억 등)이 나오지 않음"""
import sys, asyncio, json, re, os, tempfile
from playwright.async_api import async_playwright
HTML = sys.argv[1]
res = []
def ck(n, c, extra=""): res.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + (" " + str(extra) if extra else ""))
SRC = open(HTML, encoding="utf-8").read()
m = re.search(r'(<script[^>]*id="cx-data"[^>]*>)(.*?)(</script>)', SRC, re.S)
DATA = json.loads(m.group(2))
def with_data(d):
    p = tempfile.mkstemp(suffix=".html", prefix="zero_")[1]
    open(p, "w", encoding="utf-8").write(SRC[:m.start(2)] + json.dumps(d, ensure_ascii=False).replace("</", "<\\/") + SRC[m.end(2):])
    return p
async def row(pg, cid):
    await pg.wait_for_timeout(300)
    return await pg.locator('#sum tbody tr[data-id="%s"]' % cid).text_content()
async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await (await b.new_context(viewport={"width": 1440, "height": 1000})).new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
        C = {c["id"]: c for c in DATA["complexes"]}
        # 실제 데이터
        await pg.goto("file://" + HTML); await pg.wait_for_timeout(500)
        t = await row(pg, "md_14")
        ck("84 보기: 목동 14단지(0건) 요약 행에 '매물 없음' · 가격 없음", "매물 없음" in t and "억" not in t.split("매물 없음")[0][-12:] and C["md_14"]["naver"][-1]["n"] == 0, t[:80])
        await pg.goto("file://" + HTML + "?view=59"); await pg.wait_for_timeout(500)
        for cid in ("bd_sb_woosung", "bd_sb_hyundai"):
            t = await row(pg, cid)
            ck("59 보기: %s(0건) 요약 행에 '매물 없음'" % cid, "매물 없음" in t and C[cid]["s59"]["naver"][-1]["n"] == 0, t[:80])
        # 합성: 전날 20.1억 → 오늘 0건
        D2 = json.loads(json.dumps(DATA)); c2 = [c for c in D2["complexes"] if c["id"] == "md_14"][0]
        prev = dict(c2["naver"][-1], d="2026-12-09", at="2026-12-09 10:00 KST", n=3, p=201000, k=1, dong="1401", fl="5/15층", excl=[], note="합성 전날 읽기")
        c2["naver"] = [prev] + c2["naver"]
        f = with_data(D2)
        await pg.goto("file://" + f); await pg.wait_for_timeout(500)
        t = await row(pg, "md_14")
        ck("합성(전날 20.1억 → 오늘 0건): 이어쓰지 않고 '매물 없음'", "매물 없음" in t and "20.1억" not in t and "20.10억" not in t, t[:100])
        await pg.locator('#sum tbody tr[data-id="md_14"]').click(); await pg.wait_for_timeout(300)
        kp = await pg.text_content("#kpis")
        ck("합성: KPI '실거주 가능 최저 호가'도 '매물 없음'(이전 값 없음)", "매물 없음" in kp and "20.1억" not in kp, kp[:100])
        os.unlink(f)
        ck("JS 오류 없음", not errs, errs[:2])
        await b.close()
asyncio.run(run())

# ---- 추가: '읽지 않음'(URL 없음/pending/누락) vs '매물 0건 읽음' 구분 (84·59) ----
def variant(mutate):
    D3 = json.loads(json.dumps(DATA)); mutate(D3)
    return with_data(D3)
def cx(D3, cid): return [c for c in D3["complexes"] if c["id"] == cid][0]
def mk_unread(size, pending):
    def f(D3):
        c = cx(D3, "bp_onebailey")
        tgt = c["s59"] if size == 59 else c
        tgt["naver"] = []            # 그날 읽지 않음
        tgt["nv_state"] = "url_pending" if pending else "unread"
        tgt["naver_url"] = None if pending else tgt.get("naver_url")
    return f
async def run2():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await (await b.new_context(viewport={"width": 1440, "height": 1000})).new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
        for size, view in ((84, ""), (59, "?view=59")):
            for pending in (True, False):
                f = variant(mk_unread(size, pending))
                await pg.goto("file://" + f + view); await pg.wait_for_timeout(500)
                t = await pg.locator('#sum tbody tr[data-id="bp_onebailey"] td').nth(1).text_content()
                want = "URL 확인 중" if pending else "수집 예정"
                ck("%d 보기: 반포 원베일리 %s → 요약 표 '%s' · '매물 없음' 아님" % (size, "URL 없음(pending)" if pending else "URL은 있으나 그날 읽지 않음", want), want in t and "매물 없음" not in t, t)
                await pg.locator('#sum tbody tr[data-id="bp_onebailey"]').click(); await pg.wait_for_timeout(300)
                kp = await pg.text_content("#kpis"); dt = await pg.text_content("#detail")
                ck("%d 보기: 반포 원베일리 읽지 않음 → KPI·상세도 '%s' · '매물 없음' 아님" % (size, want), want in kp and "매물 없음" not in kp and want in dt and "매물 없음" not in dt, (kp[:60], dt[-80:]))
                os.unlink(f)
            # 실제 0건 읽기: 매물 없음 유지
        for size, view, cid in ((84, "", "md_14"), (59, "?view=59", "bd_sb_woosung"), (59, "?view=59", "bd_sb_hyundai")):
            await pg.goto("file://" + HTML + view); await pg.wait_for_timeout(500)
            t = await pg.locator('#sum tbody tr[data-id="%s"] td' % cid).nth(1).text_content()
            ck("%d 보기: %s 매물 0건 읽음 → '매물 없음' · '수집 예정' 아님" % (size, cid), "매물 없음" in t and "수집 예정" not in t and "URL 확인 중" not in t, t)
        # 이전 가격이 있다가 최신 날짜에 읽지 않은 경우: 이전 가격을 현재 값으로 쓰지 않음
        def stale(D3):
            c = cx(D3, "dc_eunma"); last = c["naver"][-1]
            c["naver"] = [x for x in c["naver"] if x["d"] != last["d"]]   # 최신 날짜 읽기 제거
            c["nv_state"] = "unread"
        f = variant(stale)
        await pg.goto("file://" + f); await pg.wait_for_timeout(500)
        t = await pg.locator('#sum tbody tr[data-id="dc_eunma"] td').nth(1).text_content()
        ck("84 보기: 이전 읽기는 있으나 최신 날짜 읽기 없음 → '수집 예정'(이전 가격 이어쓰기 없음)", "수집 예정" in t and "억" not in t, t)
        os.unlink(f)
        ck("JS 오류 없음(추가)", not errs, errs[:2])
        await b.close()
asyncio.run(run2())
f = [n for n, ok in res if not ok]
print("RESULT %d / %d" % (len(res) - len(f), len(res)))
sys.exit(1 if f else 0)
