"""근저당 설정 가능 매물 표시 검사(2026-12-14): 84·59 보기 × 1440·390, 요약 표·모바일 카드·상세 줄·호가 기록·참고 읽기, 없는 단지는 아무것도 안 보임, 가로 넘침 없음.
사용: python3 tests/ui_mortgage_test.py <complexes.html 절대경로> [스크린샷 폴더]"""
import sys, asyncio, json, re, os, tempfile
from playwright.async_api import async_playwright
HTML = sys.argv[1]; SHOT = sys.argv[2] if len(sys.argv) > 2 else None
if SHOT: os.makedirs(SHOT, exist_ok=True)
res = []
def ck(n, c, extra=""): res.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (" " + str(extra)[:300] if extra else ""))
SRC = open(HTML, encoding="utf-8").read()
m = re.search(r'(<script[^>]*id="cx-data"[^>]*>)(.*?)(</script>)', SRC, re.S)
DATA = json.loads(m.group(2))
def _real(view):
    """화면에 보이는 최신 읽기(마지막 행)에 mg가 있는 단지 — 데이터에서 직접 계산(날짜가 바뀌어도 유효)."""
    out = set()
    for c in DATA["complexes"]:
        L = (c.get("naver") or []) if view == "84" else ((c.get("s59") or {}).get("naver") or [])
        st = c.get("nv_state") if view == "84" else (c.get("s59") or {}).get("nv_state")
        if L and L[-1].get("mg") and st not in ("unread", "url_pending"): out.add(c["id"])
    return out
REAL84 = _real("84"); REAL59 = _real("59")
print("실데이터 기대 단지 84:", sorted(REAL84), "59:", sorted(REAL59))
# 합성: 가격·한도가 있는 경우(한도 6억 / 최대 10억 / 가격 없이 한도만)
SYN = json.loads(json.dumps(DATA))
by = {c["id"]: c for c in SYN["complexes"]}
def last(L): return L[-1]
a = last(by["apgu_sinhd"]["naver"]); a["mg"] = {"p": a["p"] + 5000, "lim": "6억", "note": "집주인 근저당 6억 가능 (합성 테스트)"}
b = last(by["dc_eunma"]["naver"]); b["mg"] = {"p": b["p"] + 3000, "lim": "최대 10억", "note": "근저당 최대 10억 (합성 테스트)"}
c59 = by["bp_acro"]["s59"]["naver"]; c59[-1]["mg"] = {"p": c59[-1]["p"] + 2000, "lim": "금액 미기재(협의)", "note": "매도인 근저당 가능 (합성 테스트)"}
def with_data(d):
    p = tempfile.mkstemp(suffix=".html", prefix="mg_")[1]
    open(p, "w", encoding="utf-8").write(SRC[:m.start(2)] + json.dumps(d, ensure_ascii=False).replace("</", "<\\/") + SRC[m.end(2):])
    return p
SYNP = with_data(SYN)
async def sel(pg, cid):
    await pg.evaluate("c=>window.__cx.select(c)", cid); await pg.wait_for_timeout(150)
async def open_ask(pg):
    ex = await pg.evaluate("document.querySelector('[data-fold=ask]').getAttribute('aria-expanded')")
    if ex != "true":
        await pg.click("[data-fold=ask]"); await pg.wait_for_timeout(100)
async def over(pg, tag):
    w = await pg.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    ck(tag + ": 페이지 가로 넘침 없음 %s" % w, w[0] <= w[1])
async def run():
    async with async_playwright() as p:
        br = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for dev, vp, mob in (("1440", {"width": 1440, "height": 1000}, False), ("390", {"width": 390, "height": 844}, True)):
            for view in ("84", "59"):
                for name, path in (("실데이터", HTML), ("합성", SYNP)):
                    ctx = await br.new_context(viewport=vp, device_scale_factor=2 if mob else 1, is_mobile=mob, has_touch=mob)
                    pg = await ctx.new_page(); errs = []
                    pg.on("pageerror", lambda e: errs.append(str(e)))
                    await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
                    await pg.goto("file://" + path + ("?view=59" if view == "59" else "")); await pg.wait_for_timeout(500)
                    tag = "%s %s %s" % (dev, view, name)
                    ck(tag + ": 페이지 오류 없음", not errs, errs)
                    exp = (REAL84 if view == "84" else REAL59) if name == "실데이터" else ((REAL84 | {"apgu_sinhd", "dc_eunma"}) if view == "84" else (REAL59 | {"bp_acro"}))
                    syn_only = ({"apgu_sinhd", "dc_eunma"} if view == "84" else {"bp_acro"}) if name == "합성" else exp
                    # 요약 표(데스크톱)·모바일 카드(모바일)에 근저당 줄
                    selr = ".mc" if mob else "#sum tbody tr"
                    got = await pg.evaluate("s=>[...document.querySelectorAll(s)].filter(r=>/근저당/.test(r.textContent)).map(r=>r.dataset.id)", selr)
                    ck(tag + ": %s — 근저당 표시 단지 = 기대(%d곳)" % ("모바일 카드" if mob else "요약 표", len(exp)), set(got) == exp and len(got) == len(exp), (sorted(got), sorted(exp)))
                    other = await pg.evaluate("s=>[...document.querySelectorAll(s)].filter(r=>!/근저당/.test(r.textContent)).length", selr)
                    ck(tag + ": 근저당 없는 단지는 그대로(%d곳, 근저당 글자 없음)" % other, other > 20)
                    # 숫자가 지어지지 않았는지: 실데이터는 '가격 미기재', 합성은 입력한 값만
                    if name == "실데이터":
                        txt = await pg.evaluate("s=>[...document.querySelectorAll(s)].filter(r=>/근저당/.test(r.textContent)).map(r=>r.querySelector('.mgl').textContent)", selr)
                        ck(tag + ": 실데이터 보조 문구는 '근저당 …' 형식", all(t.startswith("근저당 ") for t in txt), txt)
                    else:
                        tt = await pg.evaluate("s=>Object.fromEntries([...document.querySelectorAll(s)].filter(r=>/근저당/.test(r.textContent)).map(r=>[r.dataset.id,r.querySelector('.mgl').textContent]))", selr)
                        if view == "84":
                            ck(tag + ": 한도 6억 → '(최대 6억)', 최대 10억 → '(최대 10억)'", tt.get("apgu_sinhd", "").endswith("(최대 6억)") and tt.get("dc_eunma", "").endswith("(최대 10억)") and tt["apgu_sinhd"].startswith("근저당 "), tt)
                        else:
                            ck(tag + ": 한도 미기재 → '(한도 협의)'", tt.get("bp_acro", "").endswith("(한도 협의)"), tt)
                    # 상세 카드 줄(#mgrow)
                    for cid in sorted(syn_only)[:2]:
                        await sel(pg, cid)
                        vis = await pg.evaluate("(()=>{const e=document.getElementById('mgrow');return [!e.hidden&&e.offsetHeight>0,e.textContent,e.scrollWidth<=e.clientWidth+1]})()")
                        ck(tag + ": 상세 %s 근저당 줄 보임·넘침 없음" % cid, vis[0] and "근저당 가능 매물" in vis[1] and "최저 호가와 별도" in vis[1] and vis[2], vis[1])
                        if name == "합성":
                            want = {"apgu_sinhd": ("6억", True), "dc_eunma": ("최대 10억", True), "bp_acro": ("한도 미기재(협의)", True)}[cid]
                            ck(tag + ": 상세 %s 한도 문구 '%s'" % (cid, want[0]), want[0] in vis[1] and "억" in vis[1], vis[1])
                        else:
                            ck(tag + ": 상세 %s 한도 문구 있음('한도 미기재(협의)' 또는 '최대 …')" % cid, "한도 미기재(협의)" in vis[1] or "최대 " in vis[1], vis[1])
                        # 호가 기록: 그 날짜 행
                        await open_ask(pg)
                        row = await pg.evaluate("(()=>{const t=document.querySelector('#asktbl tbody tr:nth-child(2)');return t?t.textContent:''})()")
                        ck(tag + ": 호가 기록 최신 행에 근저당 표시 %s" % cid, "근저당" in row, row[:120])
                    # 근저당 없는 단지: 줄이 안 보이고 호가 기록 행에도 없음
                    NOMG = "apgu_hd101314" if view == "84" else "gp_jugong5"
                    await sel(pg, NOMG)
                    hid = await pg.evaluate("(()=>{const e=document.getElementById('mgrow');return [e.hidden,e.offsetHeight,e.textContent.length]})()")
                    ck(tag + ": 근저당 없는 단지(%s)는 줄이 숨겨짐" % NOMG, hid[0] and hid[1] == 0 and hid[2] == 0, hid)
                    txt = await pg.evaluate("document.getElementById('asktbl').textContent")
                    ck(tag + ": 근저당 없는 단지 호가 기록에 '근저당' 글자 없음", "근저당" not in txt)
                    # 참고 읽기(실데이터: bp_sbp2 84)
                    if name == "실데이터" and view == "84":
                        await sel(pg, "bp_sbp2")
                        mt = await pg.evaluate("document.getElementById('cxmeta').textContent")
                        ck(tag + ": 참고 읽기 줄에 '근저당 44.2억(한도 협의)'", "근저당 44.2억(한도 협의)" in mt, mt[-160:])
                    if name == "실데이터":
                        BADX = {"bp_banpoxi"} if view == "84" else {"bp_onebailey", "bp_banpoxi", "gc_sur"}
                        ck(tag + ": 12/15 기준으로 제외된 단지(%s)는 근저당 표시 없음" % ",".join(sorted(BADX)), not (BADX & set(got)), sorted(got))
                    await over(pg, tag)
                    # 스크린샷: 실데이터 + 합성(가격·한도 있는 모습)
                    if SHOT and name in ("실데이터", "합성"):
                        pfx = os.path.join(SHOT, "%s_%s_%s" % (dev, view, "real" if name == "실데이터" else "synthetic"))
                        top = sorted(syn_only)[0]
                        await sel(pg, top)
                        await pg.evaluate("window.scrollTo(0,0)")
                        tgt = "#mcards" if mob else ".sumtbl"
                        loc = pg.locator(".mc[data-id='%s']" % top) if mob else pg.locator("#sum tbody tr[data-id='%s']" % top)
                        await loc.scroll_into_view_if_needed()
                        await pg.screenshot(path=pfx + "_01_summary.png")
                        await pg.locator("#mgrow").scroll_into_view_if_needed()
                        await pg.evaluate("window.scrollBy(0,-140)")
                        await pg.screenshot(path=pfx + "_02_detail.png")
                        await open_ask(pg)
                        await pg.locator("#asktbl").scroll_into_view_if_needed()
                        await pg.screenshot(path=pfx + "_03_askhistory.png")
                    await ctx.close()
        await br.close()
asyncio.run(run())
try: os.remove(SYNP)
except Exception: pass
print("RESULT %d / %d" % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
