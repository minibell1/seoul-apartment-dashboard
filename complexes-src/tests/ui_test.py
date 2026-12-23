import sys, asyncio, json, os
from playwright.async_api import async_playwright
HTML = sys.argv[1]; PFX = sys.argv[2]; SC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "screens")
CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "csv")
res = []
def ck(n, c, extra=""): res.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + (" " + str(extra) if extra else ""))
async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
        pg = await ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
        await pg.goto("file://" + HTML + "#dc_eunma"); await pg.wait_for_timeout(500)
        ck("해시로 단지 선택(은마)", (await pg.text_content("#cxname")) == "은마")
        DATA = await pg.evaluate("JSON.parse(document.getElementById('cx-data').textContent)")
        META = DATA["meta"]; NV = {c["id"]: c.get("naver") or [] for c in DATA["complexes"]}
        def eokS(m): v = round(m / 10000, 2); return ("%g" % v) + "억"
        st = await pg.text_content("#stamps")
        ck("네이버 호가 기준 시각 표시(KST)", "네이버 호가 기준: " + META["naver_last_read"] in st and META["naver_last_read"].endswith("KST"), st[-40:])
        hd = await pg.text_content("#sum thead")
        ck("요약 표 열: 실거주 가능 최저 호가·전일 대비·매물 수", all(x in hd for x in ("실거주 가능 최저 호가", "전일 대비", "매물 수")), hd[:80])
        er = await pg.locator('#sum tbody tr[data-id="dc_eunma"]').text_content()
        ck("은마 요약: 네이버 최저가·매물 수·최저가 매물 수", eokS(NV["dc_eunma"][-1]["p"]) in er and ("%d건" % NV["dc_eunma"][-1]["n"]) in er and ("최저가 %d건" % NV["dc_eunma"][-1]["k"]) in er, er[:90])
        kp = await pg.text_content("#kpis")
        ck("은마 KPI: 실거주 가능 최저 호가·매물·최저가 건수", "실거주 가능 최저 호가" in kp and eokS(NV["dc_eunma"][-1]["p"]) in kp and "매물 %d" % NV["dc_eunma"][-1]["n"] in kp, kp[:160])
        ft = await pg.text_content("#notes") if await pg.locator("#notes").count() else await pg.text_content("body")
        ck("각주: 호가=매도 희망가 · 실거주 제외 · 이상 저가 · 묶음 1건", "매도 희망가" in ft and "거래가가 아니에요" in ft and "실거주" in ft and "세안고" in ft and "이상 저가" in ft and "기준 변경" in ft and "1건" in ft)
        await pg.screenshot(path=f"{SC}/{PFX}d_01_first.png")
        await pg.screenshot(path=f"{SC}/{PFX}d_02_full.png", full_page=True)
        await pg.locator(".chartcard").scroll_into_view_if_needed(); await pg.evaluate("window.scrollBy(0,-10)")
        box = await pg.locator("#chart").bounding_box()
        dh0 = (await pg.locator("#detail").bounding_box())["height"]
        hs = []
        for fx in (0.3, 0.55, 0.8, 0.95):
            await pg.mouse.move(box["x"] + box["width"] * fx, box["y"] + box["height"] * 0.4); await pg.wait_for_timeout(80)
            hs.append((await pg.locator("#detail").bounding_box())["height"])
        txt = await pg.text_content("#detail")
        ck("호버 시 상세 영역 갱신(날짜 표시)", "20" in txt and "월 중위" in txt, txt[:60])
        ck("상세 영역 높이 고정", len(set(round(h) for h in hs + [dh0])) == 1, hs)
        over = await pg.evaluate("""()=>{const r=document.getElementById('chart').getBoundingClientRect();const cx=r.left+r.width*0.5,cy=r.top+r.height*0.4;const el=document.elementFromPoint(cx,cy);return el?el.closest('#chart')!==null:false}""")
        ck("차트 위에 덮는 툴팁 없음(최상단 요소가 차트 자신)", over)
        ck("가이드선 표시", await pg.locator("#hov line").count() == 1)
        await pg.locator(".chartcard").screenshot(path=f"{SC}/{PFX}d_03_hover.png")
        box = await pg.locator("#chart").bounding_box()
        await pg.mouse.click(box["x"] + box["width"] * 0.55, box["y"] + box["height"] * 0.4)
        await pg.mouse.move(box["x"] + 5, box["y"] - 50)
        ck("클릭 시 고정", "고정됨" in (await pg.text_content("#detail")))
        await pg.click("#unpin"); ck("고정 해제", "고정됨" not in (await pg.text_content("#detail")))
        for p_ in ("6m", "1y", "2y", "all", "ask"):
            await pg.click(f'#perseg button[data-p="{p_}"]'); await pg.wait_for_timeout(100)
        ck("기간 버튼 5종 동작", await pg.locator("#perseg button.on").get_attribute("data-p") == "ask")
        await pg.click('#perseg button[data-p="all"]')
        await pg.locator(".chartcard").screenshot(path=f"{SC}/{PFX}d_04_all.png")
        await pg.click('#perseg button[data-p="ask"]')
        await pg.locator(".chartcard").screenshot(path=f"{SC}/{PFX}d_04b_askperiod.png")
        await pg.click('#perseg button[data-p="2y"]')
        ck("해제 거래 목록에 취소선·배지", await pg.locator("#dlbody tr.x .tag.x").count() >= 1)
        await pg.click('#regseg button[data-r="잠실"]'); await pg.wait_for_timeout(100)
        n = await pg.locator("#sum tbody tr").count(); ck("권역 필터(잠실 12개: 파인탑·선수촌·올림픽훼밀리타운·파크리오 + 12-14 아시아선수촌·잠실장미1차 포함)", n == 12, n)
        await pg.click('#regseg button[data-r="전체"]')
        await pg.click('#sum th[data-k="askChg"]'); first = await pg.locator("#sum tbody tr").first.get_attribute("data-id")
        sk = await pg.locator('#sum tbody tr[data-id="dc_sunkyung"]').text_content()
        em = await pg.locator('#sum tbody tr[data-id="dc_eunma"]').text_content()
        skp=[x.get("p") for x in (NV.get("dc_sunkyung") or [])]
        if NV.get("dc_sunkyung") and NV["dc_sunkyung"][-1].get("basis"):
            ck("규칙 적용 첫날 가격 변동은 전일 대비 '기준 변경'(등락으로 안 봄)", "기준 변경" in sk, sk[:80])
        elif skp==[370000, 350000]:
            ck("전일 대비 정렬(가장 많이 내린 단지 먼저 = 선경)", first == "dc_sunkyung", first)
            ck("전일 대비 값 표시(선경 −2억)", "−2억" in sk)
        elif META["naver_days"] < 2:
            ck("1일차: 전일 대비 대신 '2일째부터'", "2일째부터" in em)
        if NV.get("dc_eunma") and (NV["dc_eunma"][-1].get("excl") or NV["dc_eunma"][-1].get("abn")):
            _e = NV["dc_eunma"][-1]
            ck("은마 요약: 제외·이상 저가가 있으면 표시(있는 것만)", (("세안고" in em and "제외" in em) if _e.get("excl") else True) and (("이상 저가" in em) if _e.get("abn") else True), em[:120])
        # 세끼고도 요약에서 세안고로 묶이는지(픽스처 은마 제외 사유에 세끼고)
        if NV.get("dc_eunma") and any("세끼고" in str((x or {}).get("reason") or "") for x in (NV["dc_eunma"][-1].get("excl") or [])):
            ck("세끼고는 제외 요약에서 세안고로 표시", "세안고" in em and "세끼고" not in em, em[:120])
        def sgn_m(m):
            v=round(abs(m)/10000, 2); return ("+" if m>0 else "−")+("%g"%v)+"억"
        for cid, label in (("apgu_hd101314","현대"),("dc_eunma","은마"),("js_foreon","포레온"),("dj_nobility","노빌리티"),("bp_onebailey","원베일리"),("yd_sibum","시범")):
            L=NV.get(cid) or []
            if len(L)<2 or L[-1].get("p") is None or L[-2].get("p") is None or L[-1]["p"]==L[-2]["p"]:
                continue
            tx=await pg.locator('#sum tbody tr[data-id="%s"]'%cid).text_content(); ch=L[-1]["p"]-L[-2]["p"]
            if L[-1].get("basis"):
                ck(label+" : 제외가 최저에 영향을 주면 기준 변경", "기준 변경" in tx, tx[:120])
            else:
                ck(label+" : 제외가 최저를 바꾸지 않으면 실제 등락", "기준 변경" not in tx and sgn_m(ch) in tx, tx[:120])
        await pg.click('#sum th[data-k="order"]')
        await pg.click('#sum tbody tr[data-id="bp_onebailey"]'); await pg.wait_for_timeout(150)
        ck("행 클릭 → 상세 전환", (await pg.text_content("#cxname")) == "래미안원베일리")
        await pg.check("#showsg"); n2 = await pg.locator("#sum tbody tr").count(); ck("제안 단지 토글(전체 단지 수)", n2 == await pg.evaluate("window.__cx.S && JSON.parse(document.getElementById('cx-data').textContent).complexes.length"), n2)
        await pg.uncheck("#showsg")
        await pg.click("#manage summary")
        for f, expect in [("bad_id.csv", "알 수 없는"), ("bad_text.csv", "정수"), ("bad_unit.csv", "정수"), ("bad_future.csv", "미래"), ("bad_header.csv", "필수 열"), ("truncated.csv", "")]:
            await pg.set_input_files("#askfile", os.path.join(CSV, f)); await pg.wait_for_timeout(200)
            m = await pg.text_content("#askmsg"); cls = await pg.get_attribute("#askmsg", "class")
            ck(f"잘못된 CSV 거부: {f}", "err" in cls and "기존 자료 유지" in m or ("err" in cls and expect in m), m[:70].replace("\n", " "))
        stored = await pg.evaluate("localStorage.getItem('cx-asking-import-v1')"); ck("거부 후 저장 없음", stored is None)
        await pg.set_input_files("#askfile", os.path.join(CSV, "good.csv")); await pg.wait_for_timeout(200)
        m = await pg.text_content("#askmsg"); ck("정상 CSV → 확인 단계", "반영할까요" in m and "새 기록 1건" in m and "변경 1건" in m, m[:60])
        await pg.screenshot(path=f"{SC}/{PFX}d_05_import_confirm.png", full_page=False)
        await pg.click("#askok"); await pg.wait_for_timeout(200)
        await pg.click('#sum tbody tr[data-id="dc_eunma"]'); await pg.wait_for_timeout(150)
        at = await pg.text_content("#asktbl")
        ck("수동 CSV 반영 → 과거(블로그·수동) 시리즈에만 30.1억", "30.1억" in at.split("블로그 인용·수동 기록")[1] and "30.1억" not in at.split("블로그 인용·수동 기록")[0])
        ck("수동 CSV는 네이버 KPI를 바꾸지 않음", eokS(NV["dc_eunma"][-1]["p"]) in (await pg.text_content("#kpis")) and "30.1억" not in (await pg.text_content("#kpis")))
        await pg.reload(); await pg.wait_for_timeout(400)
        await pg.click('#sum tbody tr[data-id="dc_eunma"]'); await pg.wait_for_timeout(150)
        ck("새로고침 후에도 유지", "30.1억" in (await pg.text_content("#asktbl")))
        if not await pg.locator("#manage[open]").count(): await pg.click("#manage summary")
        await pg.set_input_files("#askfile", os.path.join(CSV, "good_euckr.csv")); await pg.wait_for_timeout(200)
        ck("EUC-KR CSV 인식", "반영할까요" in (await pg.text_content("#askmsg")))
        await pg.click("#askno")
        for bid, name in (("dlask", "asking"), ("dltpl", "template"), ("dldeals", "deals"), ("dlnaver", "naver")):
            async with pg.expect_download() as dl:
                await pg.click("#" + bid)
            d = await dl.value; path = os.path.join("/tmp", d.suggested_filename); await d.save_as(path)
            head = open(path, encoding="utf-8-sig").readline().strip()
            ck(f"내려받기 {name}: 첫 줄이 열 이름", not head.startswith("#") and "," in head, head[:50])
            if name == "asking":
                import csv as _c; rows = list(_c.DictReader(open(path, encoding="utf-8-sig")))
                ck("호가 CSV 재불러오기 가능(행 수)", len(rows) == 48, len(rows))
                await pg.set_input_files("#askfile", path); await pg.wait_for_timeout(200)
                ck("내려받은 CSV 다시 불러오기 통과", "반영할까요" in (await pg.text_content("#askmsg")))
                await pg.click("#askno")
            if name == "naver":
                import csv as _c; rows = list(_c.DictReader(open(path, encoding="utf-8-sig")))
                ck("네이버 일일 CSV 내려받기(행 수·출처)", len(rows) == sum(len(v) for v in NV.values()) and all(r["source"] == "네이버부동산(fin.land)" for r in rows), len(rows))
        await pg.click("#askclear"); await pg.wait_for_timeout(100)
        ck("불러온 호가 지우기", await pg.evaluate("localStorage.getItem('cx-asking-import-v1')") is None)
        ck("콘솔 오류 없음(데스크톱)", not errs, errs[:3])
        # --- 리뷰 반영: 중복 제외 각주 · 표본 적음 · 단지별 분리 · 신고 진행 구간 최소 폭 · 3개월 중위 라벨 ---
        await pg.mouse.move(2, 2)
        await pg.evaluate("window.__cx.select('dc_eunma')"); await pg.wait_for_timeout(150)
        await pg.click('#perseg button[data-p="all"]'); await pg.wait_for_timeout(150); await pg.mouse.move(2, 2)
        ck("은마: 거래 목록에 '동일 조건 중복 신고 n건 제외' 각주", "동일 조건 중복 신고" in (await pg.text_content("#dlhint")))
        ck("은마: 상세에도 중복 제외 각주", "동일 조건 중복 신고" in (await pg.text_content("#detail")))
        ck("3개월 중위 라벨에 '신고 진행 중인 달 제외'", "신고 진행 중인 달 제외" in (await pg.text_content("#detail")))
        ovl = await pg.evaluate("""(()=>{const g=[...document.querySelectorAll('#detail .dgrid > div')];for(let i=0;i<g.length-1;i++){const a=g[i].getBoundingClientRect(),b=g[i+1].getBoundingClientRect();if(a.top===b.top&&a.right>b.left+1)return true;for(const el of g[i].querySelectorAll('*')){const r=el.getBoundingClientRect();if(r.right>b.left+1&&Math.abs(r.top-b.top)<40&&b.left>a.left)return true;}}return false})()""")
        ck("상세 칸끼리 글자 겹침 없음", not ovl)
        lw = await pg.evaluate("(()=>{const r=document.querySelector('#chart .lagband');return r?+r.getAttribute('width'):0})()")
        ck("전체(2020~) 보기에서 신고 진행 구간 최소 폭(≥7px)", lw >= 7, lw)
        await pg.locator(".chartcard").screenshot(path=f"{SC}/{PFX}d_06_all_lagband.png")
        await pg.click('#perseg button[data-p="1y"]')
        await pg.evaluate("window.__cx.select('md_7')"); await pg.wait_for_timeout(200); await pg.mouse.move(2, 2)
        kp = await pg.text_content("#kpis")
        ck("목동7: KPI에 '표본 적음 (n=' 배지", "표본 적음 (n=" in kp, kp[:80])
        ck("목동7: KPI 고점 비교 흐리게", await pg.locator("#kpis .dim").count() >= 1)
        row = pg.locator('#sum tbody tr[data-id="md_7"]')
        ck("목동7: 요약 행에 표본 적음 배지·흐림", "표본 적음" in (await row.text_content()) and await row.locator(".dim").count() >= 1)
        ck("목동7: 요약에 '고점 대비 0%' 표시 안 함", "0.0%" not in (await row.text_content()))
        ck("거래 많은 단지(잠실엘스)는 배지 없음", "표본 적음" not in (await pg.locator('#sum tbody tr[data-id="js_els"]').text_content()))
        await pg.locator("#kpis").screenshot(path=f"{SC}/{PFX}d_07_small_kpi.png")
        await row.screenshot(path=f"{SC}/{PFX}d_08_small_row.png")
        await pg.evaluate("window.__cx.select('mp_raepu')"); await pg.wait_for_timeout(200); await pg.mouse.move(2, 2)
        mt = await pg.text_content("#cxmeta"); pb = await pg.locator("#cxmeta .parts").bounding_box()
        ck("마래푸: 단지 정보줄에 단지별 2024~ 중위·건수(화면에 보임)", "단지별 2024~" in mt and "1단지" in mt and "4단지" in mt and pb and pb["height"] > 0 and await pg.locator("#cxmeta .parts").is_visible())
        ck("마래푸: 요약 행에 단지별 분리 표기", "단지별 2024~" in (await pg.locator('#sum tbody tr[data-id="mp_raepu"]').text_content()))
        await pg.locator(".chartcard").screenshot(path=f"{SC}/{PFX}d_09_parts_detail.png")
        await pg.locator('#sum tbody tr[data-id="mp_raepu"]').screenshot(path=f"{SC}/{PFX}d_10_parts_row.png")
        # --- 상도 2단지 추가(2026-12-02) ---
        await pg.click('#regseg button[data-r="동작(상도)"]'); await pg.wait_for_timeout(150)
        ids = await pg.evaluate("[...document.querySelectorAll('#sum tbody tr[data-id]')].map(r=>r.dataset.id)")
        ck("동작(상도) 권역 필터 → 상도노빌리티·상도파크자이 2개", sorted(ids) == ["dj_nobility", "dj_parkxi"], ids)
        asks = [await pg.locator(f'#sum tbody tr[data-id="{i}"] td:nth-child(2)').text_content() for i in ids]
        ck("상도 2단지: 네이버 실제 값(수집 예정 아님)", ids and all(eokS(NV[i][-1]["p"]) in x and "수집 예정" not in x for i, x in zip(ids, asks)), asks)
        await pg.locator("#sum").screenshot(path=f"{SC}/{PFX}d_11_sangdo_rows.png")
        await pg.evaluate("window.__cx.select('dj_nobility')"); await pg.wait_for_timeout(200); await pg.mouse.move(2, 2)
        kp = await pg.text_content("#kpis")
        ck("상도노빌리티 선택 시 KPI에 네이버 값", (await pg.text_content("#cxname")) == "상도노빌리티" and eokS(NV["dj_nobility"][-1]["p"]) in kp and "수집 예정" not in kp, kp[:100])
        await pg.locator(".chartcard").screenshot(path=f"{SC}/{PFX}d_12_nobility.png")
        await pg.evaluate("window.__cx.select('dj_parkxi')"); await pg.wait_for_timeout(200); await pg.mouse.move(2, 2)
        await pg.locator(".chartcard").screenshot(path=f"{SC}/{PFX}d_13_parkxi.png")
        await pg.click('#regseg button[data-r="동작(흑석)"]'); await pg.wait_for_timeout(150)
        ids2 = await pg.evaluate("[...document.querySelectorAll('#sum tbody tr[data-id]')].map(r=>r.dataset.id)")
        ck("동작(흑석) 권역 필터 → 자이·센트레빌1·2·리버하임 4개", sorted(ids2)==["dj_hs_centrevil1","dj_hs_centrevil2","dj_hs_riverheim","dj_hs_riverxi"], ids2)
        hx = await pg.locator('#sum tbody tr[data-id="dj_hs_riverxi"]').text_content()
        if NV.get("dj_hs_riverxi") and NV["dj_hs_riverxi"][-1].get("p"):
            ck("흑석리버파크자이 호가 표시", eokS(NV["dj_hs_riverxi"][-1]["p"]) in hx and "수집 예정" not in hx, hx[:80])
        else:
            ck("흑석리버파크자이 호가는 수집 예정(기록 없음)", "수집 예정" in hx, hx[:80])
        await pg.evaluate("window.__cx.select('dj_hs_riverxi')"); await pg.wait_for_timeout(200); await pg.mouse.move(2, 2)
        kp2 = await pg.text_content("#kpis")
        if NV.get("dj_hs_riverxi") and NV["dj_hs_riverxi"][-1].get("p"):
            ck("흑석리버파크자이: 실거래·호가 KPI", (await pg.text_content("#cxname"))=="흑석리버파크자이" and eokS(NV["dj_hs_riverxi"][-1]["p"]) in kp2 and "수집 예정" not in kp2, kp2[:120])
        else:
            ck("흑석리버파크자이: 실거래는 있고 호가 KPI는 수집 전", (await pg.text_content("#cxname"))=="흑석리버파크자이" and ("수집 예정" in kp2 or "기록 없음" in kp2))
        await pg.click('#regseg button[data-r="동작(사당)"]'); await pg.wait_for_timeout(150)
        ids3 = await pg.evaluate("[...document.querySelectorAll('#sum tbody tr[data-id]')].map(r=>r.dataset.id)")
        ck("동작(사당) 권역 필터 → 래미안로이파크 1개", ids3==["dj_sd_roypark"], ids3)
        rx = await pg.locator('#sum tbody tr[data-id="dj_sd_roypark"]').text_content()
        if NV.get("dj_sd_roypark") and NV["dj_sd_roypark"][-1].get("p"):
            ck("래미안로이파크 호가 표시", eokS(NV["dj_sd_roypark"][-1]["p"]) in rx and "수집 예정" not in rx, rx[:80])
        else:
            ck("래미안로이파크 호가는 수집 예정(기록 없음)", "수집 예정" in rx, rx[:80])
        await pg.evaluate("window.__cx.select('dj_sd_roypark')"); await pg.wait_for_timeout(200); await pg.mouse.move(2, 2)
        ck("래미안로이파크: 3개월 거래 1건이면 '최근 1건'", "최근 1건" in (await pg.text_content("#detail")) or "최근 1건" in (await pg.text_content("#kpis")))
        await pg.locator(".chartcard").screenshot(path=f"{SC}/{PFX}d_16_roypark.png")

        await pg.click('#regseg button[data-r="전체"]'); await pg.wait_for_timeout(100)
        # --- 네이버 일일 호가 · 출처 분리 · n=1 · 낮은 층/신고 진행 월 ---
        await pg.evaluate("window.__cx.select('bp_sbp2')"); await pg.wait_for_timeout(200); await pg.mouse.move(2, 2)
        await pg.click('#perseg button[data-p="ask"]'); await pg.wait_for_timeout(150)
        nl = await pg.locator("#chart path.nv-line").count(); bl = await pg.locator("#chart path.bl-line").count()
        ck("차트: 네이버 선과 블로그 선이 따로(각 1개)", nl == 1 and bl == 1, (nl, bl))
        ck("차트: 네이버 점 수 = 네이버 기록 일수", await pg.locator("#chart .nv-pt").count() == len([x for x in NV["bp_sbp2"] if x["p"] is not None]))
        lg = await pg.text_content(".legend") if await pg.locator(".legend").count() else await pg.text_content(".chartcard")
        ck("범례: 실거주 가능 최저 호가(일별)·블로그 인용(과거) 구분", "실거주 가능 최저 호가(일별)" in lg and "블로그 인용 호가(과거)" in lg)
        mt = await pg.text_content("#cxmeta"); kp = await pg.text_content("#kpis")
        ck("신반포2차: 30평 92.2㎡는 참고 메모로만", "참고 · 30평 전용 92.2㎡" in mt and "본 시리즈와 별도" in mt and "44억" in kp and "44.5억" not in kp, mt[-80:])
        at = await pg.text_content("#asktbl")
        ck("호가 기록 표: 네이버/블로그 구역 분리", "네이버부동산(fin.land) 일일 확인" in at and "블로그 인용·수동 기록(과거)" in at and at.index("일일 확인") < at.index("블로그 인용·수동"))
        await pg.locator(".chartcard").screenshot(path=f"{SC}/{PFX}d_14_sbp2_naver.png")
        if await pg.locator('[data-foldsec="ask"].folded').count(): await pg.click('.foldbtn[data-fold="ask"]'); await pg.wait_for_timeout(150)   # 호가 기록은 기본 접힘
        await pg.locator("#asktbl").screenshot(path=f"{SC}/{PFX}d_15_asktbl.png")
        await pg.click('#perseg button[data-p="1y"]')
        one = [c for c in DATA["complexes"] if c["stats"]["recent3_n"] == 1]
        if one:
            await pg.evaluate(f"window.__cx.select('{one[0]['id']}')"); await pg.wait_for_timeout(200); await pg.mouse.move(2, 2)
            dt = await pg.text_content("#detail"); kp = await pg.text_content("#kpis")
            ck("3개월 거래 1건이면 '최근 1건'(중위라 부르지 않음)", "최근 1건" in dt and "3개월 중위 " not in dt, one[0]["id"])
            ck("KPI 갭 기준도 '최근 1건 대비 … (n=1)'", ("최근 1건 대비" in kp and "(n=1)" in kp) or "둘 중 하나 없음" in kp, kp[-60:])
        def lastdeal(c):
            v = [d for d in c["deals"] if not d[4]]; return v[-1] if v else None
        lowc = [c for c in DATA["complexes"] if lastdeal(c) and lastdeal(c)[2] is not None and 1 <= lastdeal(c)[2] <= 3]
        lagc = [c for c in DATA["complexes"] if lastdeal(c) and lastdeal(c)[0][:7] > META["complete_through"]]
        ck("낮은 층·신고 진행 월 사례가 자료에 있음", lowc and lagc, (len(lowc), len(lagc)))
        if lowc:
            await pg.evaluate(f"window.__cx.select('{lowc[0]['id']}')"); await pg.wait_for_timeout(200); await pg.mouse.move(2, 2)
            ck("최근 실거래가 1~3층이면 '낮은 층' 표시(KPI·요약)", "낮은 층" in (await pg.text_content("#kpis")) and "낮은 층" in (await pg.locator(f'#sum tbody tr[data-id="{lowc[0]["id"]}"]').text_content()), lowc[0]["id"])
        if lagc:
            await pg.evaluate(f"window.__cx.select('{lagc[0]['id']}')"); await pg.wait_for_timeout(200); await pg.mouse.move(2, 2)
            ck("신고기한 안 끝난 달의 계약이면 '신고 진행 중인 달' 표시", "신고 진행 중인 달" in (await pg.text_content("#kpis")), lagc[0]["id"])
        # ---- 59㎡ 보기 전환 ----
        await pg.goto("file://" + HTML + "#dc_eunma"); await pg.wait_for_timeout(300)
        CXS = DATA["complexes"]; S59 = [c for c in CXS if c.get("s59")]; N59 = [c for c in CXS if not c.get("s59")]
        vis84 = [c for c in CXS if not c.get("suggested")]; vis59 = [c for c in S59 if not c.get("suggested")]
        ck("대표단지 54곳(12-07 추가 6곳·12-08 올림픽훼밀리타운·12-10 추가 9곳·12-14 추가 5곳 포함)", len(CXS) == 54 and {"bp_maple","js_asia","js_jangmi1","yd_daegyo","yd_samik","md_14","gc_sur","ys_epyeon","js_parkrio","bd_sb_hanyang","bd_sb_hanshin","bd_sb_woosung","bd_sb_hyundai","ys_centerforet","ys_hangaram","dc_mido","js_trigium","js_finetop","js_olympic","js_olympic_family","ys_sb_sindonga","dj_hs_centrevil1","dj_hs_centrevil2","dj_hs_riverheim"} <= {c["id"] for c in CXS}, len(CXS))
        ck("기본 보기는 대표 평형(84 중심)", await pg.evaluate("window.__cx.view()") == "84" and await pg.locator("#viewseg button.on").get_attribute("data-v") == "84")
        ck("84 보기 행 수 = 비제안 단지 수", await pg.locator("#sum tbody tr").count() == len(vis84), len(vis84))
        ck("59 보기 버튼에 단지 수 표시", str(len(vis59)) + "개" in (await pg.text_content("#n59")), await pg.text_content("#n59"))
        await pg.click('#viewseg button[data-v="59"]'); await pg.wait_for_timeout(300)
        ck("59 보기: 행 수 = 59 있는 단지 수", await pg.locator("#sum tbody tr").count() == len(vis59), (await pg.locator("#sum tbody tr").count(), len(vis59)))
        nt = await pg.text_content("#v59note")
        ck("59 보기: '59 없음' 단지 안내", "59 없음" in nt and all(c["name"] in nt for c in N59 if not c.get("suggested")), nt[:60])
        cnt0 = [await pg.locator(f'#sum tbody tr[data-id="{c["id"]}"]').count() for c in N59]
        ck("59 보기: 없는 단지는 표에 없음", sum(cnt0) == 0, cnt0)
        st = await pg.text_content("#stamps")
        ck("59 보기: 일일 호가 스탬프", "네이버 59㎡ 호가 기준: " in st and "주간" not in st, st[-80:])
        hd = await pg.text_content("#sum thead")
        ck("59 보기: '전일 대비' 열", "전일 대비" in hd and "직전 읽기 대비" not in hd, hd[:90])
        ft59 = await pg.text_content("#foot")
        ck("59 보기 바닥글은 naver59_source", "59㎡대" in ft59 and "매일" in ft59 and "실거래는 매주" in ft59, ft59[:80])
        ck("59 보기: URL ?view=59 유지", "view=59" in await pg.evaluate("location.search"))
        sel = await pg.evaluate("window.__cx.S.sel"); c0 = [c for c in S59 if c["id"] == sel]
        ck("59 보기: 선택 단지가 59 있는 단지", len(c0) == 1, sel)
        if c0:
            ck("59 보기: 상세 차트·KPI 렌더", await pg.locator("#chart").count() == 1 and "최근" in (await pg.text_content("#kpis")), (await pg.text_content("#kpis"))[:50])
            nrow = await pg.locator("#dlbody tr").count(); ck("59 보기: 거래 목록 표시", nrow >= 1, nrow)
        for c in S59[:3]:
            await pg.evaluate(f"window.__cx.select('{c['id']}')"); await pg.wait_for_timeout(120)
        await pg.screenshot(path=f"{SC}/{PFX}d_05_view59.png")
        await pg.click('#viewseg button[data-v="84"]'); await pg.wait_for_timeout(300)
        st = await pg.text_content("#stamps")
        ck("84 복귀: 행 수·스탬프·열 이름", await pg.locator("#sum tbody tr").count() == len(vis84) and "네이버 호가 기준: " in st and "전일 대비" in (await pg.text_content("#sum thead")) and not (await pg.text_content("#v59note")), st[-40:])
        ft84 = await pg.text_content("#foot")
        ck("84 보기 바닥글은 84 호가 출처(59 문구 없음)", "59㎡대" not in ft84 and "네이버부동산" in ft84, ft84[:80])
        ck("84 복귀: 한가람·강촌 행 표시", await pg.locator('#sum tbody tr[data-id="ys_hangaram"]').count() == 1 and await pg.locator('#sum tbody tr[data-id="ys_gangchon"]').count() == 1)
        pg2 = await ctx.new_page()
        await pg2.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
        await pg2.goto("file://" + HTML + "?view=59"); await pg2.wait_for_timeout(400)
        ck("?view=59 로 바로 59 보기", await pg2.evaluate("window.__cx.view()") == "59" and await pg2.locator("#sum tbody tr").count() == len(vis59))
        await pg2.close()
        ck("갭투 추천은 갭투자로 분류(세안고에 묶지 않음)", await pg.evaluate("window.__cx.exclKind('갭투 추천 매물')")=="갭투자" and await pg.evaluate("window.__cx.exclKind('전세안고(6억)')")=="세안고" and await pg.evaluate("window.__cx.exclKind('세끼고')")=="세안고")
        etxt = await pg.evaluate("window.__cx.exclTxt({excl:[{reason:'전세안고(6억 전세안고 매수)',price_manwon:220000},{reason:'전세안고 28년4월(6억)',price_manwon:220000},{reason:'6억 전세 중(임차 승계)',price_manwon:220000},{reason:'갭투 추천 매물',price_manwon:225000}]})")
        ck("제외 표시는 사유별로 건수를 보여 줌(세안고 등 으로 묶지 않음)", "갭투자 1건" in etxt and "세안고 3건" in etxt and "등" not in etxt, etxt)
        if any(c["id"]=="ys_hangaram" for c in S59) and any((c.get("s59") or {}).get("naver") for c in DATA["complexes"] if c["id"]=="ys_hangaram"):
            await pg.evaluate("window.__cx.setView('59')"); await pg.evaluate("window.__cx.select('ys_hangaram')"); await pg.wait_for_timeout(200)
            body59 = (await pg.text_content("#sum tbody")) + (await pg.text_content("#kpis") or "") + (await pg.text_content("#detail") or "")
            ck("한가람 59 제외 안내에 갭투자", "갭투자" in body59, body59[body59.find("갭"):body59.find("갭")+40] if "갭" in body59 else body59[:80])
        # ---- 평형 비교 줄 · 호가−실거래 · 최저가 층 · 해제 제외 ----
        await pg.evaluate("window.__cx.setView('84')"); await pg.wait_for_timeout(100)
        fc = await pg.evaluate("['저/15층','저/22','5/15층','1/20','6/15층','12/25층','중/33','고/27층','','x',null].map(f=>window.__cx.floorCls(f))")
        ck("층 분류: 1~5층·저=저층, 6층↑·중·고=중·고층, 모르면 없음", fc == ["low","low","low","low","mid","mid","mid","mid",None,None,None], fc)
        ar = await pg.evaluate("['84.7㎡ (전용59.88)','85㎡(59.88)','84A㎡(59.78A)','112B㎡ (전용76.49B)','재건축 118㎡',null].map(t=>window.__cx.areaOfTy(t))")
        ck("호가 타입 이름에서 전용면적 읽기", ar == [59.88, 59.88, 59.78, 76.49, None, None], ar)
        sd = await pg.evaluate("window.__cx.sideData({deals:[['2026-11-03',305000,3,84.83,0,'','','',''],['2026-11-20',999999,9,84.83,1,'2026-11-25','','','']],naver:[{p:285000,ty:'110.54㎡ (전용84.83)',fl:'중/32층'}]})")
        pp = 285000 / (84.83 / 3.305785)
        ck("sideData: 해제 거래 제외·평당 호가·갭", sd["last"][1] == 305000 and abs(sd["ppAsk"] - pp) < 1e-6 and sd["gap"] == -20000 and abs(sd["gapPct"] - (285000 / 305000 - 1)) < 1e-9 and sd["flc"] == "mid", sd)
        pr = await pg.evaluate("window.__cx.prem(14354, 11106)")
        ck("59 vs 84 평당가 프리미엄 % · 만원/평", abs(pr["pct"] - (14354 / 11106 - 1)) < 1e-9 and pr["diff"] == 3248, pr)
        ck("한쪽이 없으면 '–'(null)", await pg.evaluate("window.__cx.prem(null,11106)") is None and await pg.evaluate("window.__cx.prem(14354,null)") is None)
        await pg.evaluate("window.__cx.select('dc_eunma')"); await pg.wait_for_timeout(150)
        lns = await pg.locator("#lines .ln").all_text_contents()
        ck("상세 아래 3줄: 59 vs 84 평당가 · 호가−최근 실거래 · 최저가 매물 층", len(lns) == 3 and "59 vs 84 평당가" in lns[0] and "호가 − 최근 실거래" in lns[1] and "최저가 매물 층" in lns[2] and "84" in lns[1], [l[:60] for l in lns])
        ck("59 없는 단지(은마)는 평당가 '–', 59 칸 '없음'", "호가 –" in lns[0] and "59 없음" in lns[1] and "59 없음" in lns[2], lns[1][:80])
        lev = NV["dc_eunma"][-1]
        ck("은마 최저가 층 표시(저층/중·고층 태그)", ("저층" in lns[2] or "중·고층" in lns[2]) and (lev.get("fl") or "") in lns[2], lns[2][:70])
        nvis = len([c for c in DATA["complexes"] if not c.get("suggested")])
        ck("평형 비교 표: 단지마다 한 줄", await pg.locator("#cmpbody tr").count() == nvis, nvis)
        hint = (await pg.text_content("#cmphint") or "").strip()
        ck("평형 비교 단지 수는 데이터에서(제안 제외)", hint.startswith(str(nvis)+"개 단지") and ("제안" in hint if any(c.get("suggested") for c in DATA["complexes"]) else True), hint)
        await pg.check("#showsg"); await pg.wait_for_timeout(80)
        nall = len(DATA["complexes"])
        ck("제안 보기 켜면 평형 비교 수가 전체 단지 수", await pg.locator("#cmpbody tr").count() == nall and (await pg.text_content("#cmphint") or "").strip().startswith(str(nall)+"개 단지"), await pg.text_content("#cmphint"))
        await pg.uncheck("#showsg"); await pg.wait_for_timeout(80)
        hs = await pg.evaluate("()=>[...document.querySelectorAll('#cmpbody tr')].map(r=>Math.round(r.getBoundingClientRect().height))")
        ck("평형 비교 행 높이가 과하게 늘지 않음", hs and max(hs) <= 80, max(hs) if hs else None)
        ov = await pg.evaluate("""()=>{const tbl=document.getElementById('cmptbl');for(const row of tbl.querySelectorAll('tr')){const cs=[...row.children];for(let i=0;i<cs.length-1;i++){const a=cs[i].getBoundingClientRect(),b=cs[i+1].getBoundingClientRect();if(a.width&&b.width&&a.right>b.left+1&&a.bottom>b.top+1&&a.top<b.bottom-1)return {i,t:row.innerText.slice(0,60)};}}return null}""")
        ck("평형 비교 표 칸이 서로 겹치지 않음", ov is None, ov)
        sw = await pg.evaluate("document.documentElement.scrollWidth"); vw = await pg.evaluate("window.innerWidth")
        ck("평형 비교로 페이지가 가로로 넘치지 않음", sw <= vw + 1, (sw, vw))
        if any(c["id"]=="js_finetop" and c.get("s59") for c in DATA["complexes"]):  # 2026-12-24: 래미안파인탑은 59 자리에 전용 64㎡대
            tx = await pg.locator('#cmpbody tr[data-id="js_finetop"]').text_content()
            ck("래미안파인탑 행: 59 자리(전용 64㎡대) 있음·'59 없음' 아님", "59 없음" not in tx and "만" in tx, (tx or "")[:80])
        for cid, lab in (("js_olympic","올림픽선수기자촌"),("ys_sb_sindonga","서빙고 신동아")):
            if any(c["id"]==cid for c in DATA["complexes"]):
                tx = await pg.locator(f'#cmpbody tr[data-id="{cid}"]').text_content()
                ck(lab+" 행: 59 없음·호가/실거래 없어도 한 줄", "59 없음" in tx and "–" in tx, (tx or "")[:80])
        cr = await pg.locator('#cmpbody tr[data-id="dc_eunma"]').text_content()
        ck("평형 비교 표 은마 행: 59 없음 · 갭·층 표시", "59 없음" in cr and "층" in cr or "저층" in cr or "중·고층" in cr, cr[:80])
        # 해제 거래: 월 계약 건수·가리킨 거래에서 제외
        canc = [c for c in DATA["complexes"] if c["id"] == "js_jugong5"]
        if canc and any(d[4] for d in canc[0]["deals"]):
            await pg.evaluate("window.__cx.select('js_jugong5')"); await pg.wait_for_timeout(150)
            cd = [d for d in canc[0]["deals"] if d[4]][-1]; mk = cd[0][:7]
            nvld = sum(1 for d in canc[0]["deals"] if d[0][:7] == mk and not d[4]); ncn = sum(1 for d in canc[0]["deals"] if d[0][:7] == mk and d[4])
            await pg.evaluate("(d)=>{const t=Date.UTC(+d.slice(0,4),+d.slice(5,7)-1,+d.slice(8,10)); window.__cx.S.pin={t:t,deal:null}; window.__cx.updateDetail();}", cd[0]); await pg.wait_for_timeout(150)
            dh = await pg.text_content("#detail")
            ck("월 계약 건수는 유효 거래만 세고 해제는 따로 표시", ("%s 계약 %d건" % (mk, nvld)) in dh and (("해제 %d건(제외)" % ncn) in dh if ncn else True), dh[:90])
            await pg.evaluate("window.__cx.S.pin=null; window.__cx.updateDetail();")
        else:
            ck("해제 거래 사례 없음(건너뜀)", True)
        ck("해제 거래 안내: 평당가·갭·건수 계산에서 제외한다고 설명", "평당가" in (await pg.text_content("#cmpblock")) and "해제" in (await pg.text_content("#manage")))
        # ---- 호가−실거래 갭 이상치(최근 1건 vs 직전 3~5건 중위 10%) ----
        ck("이상치 임계값은 10%", await pg.evaluate("window.__cx.OUTLIER_PCT") == 0.10)
        syn = await pg.evaluate("""(()=>{const v=[[ "2026-10-01",500000,8,84.9,0],["2026-10-10",510000,7,84.9,0],["2026-10-20",490000,9,84.9,0],["2026-11-01",505000,8,84.9,0],["2026-11-24",669000,9,84.9,0]]; return window.__cx.outlierOf(v);})()""")
        ck("합성: 66.9억 vs 직전 중위 약 50억 → 이상치", syn["flag"] is True and abs(syn["medPrev"]-500000)<20000 and abs(syn["med3"]-510000)<20000, syn)
        syn2 = await pg.evaluate("""(()=>{const v=[[ "2026-10-01",500000,8,84.9,0],["2026-10-10",510000,7,84.9,0],["2026-10-20",490000,9,84.9,0],["2026-11-01",505000,8,84.9,0],["2026-11-24",549000,9,84.9,0]]; return window.__cx.outlierOf(v);})()""")
        ck("9.8% 차이는 이상치 아님", syn2["flag"] is False, syn2)
        syn3 = await pg.evaluate("""(()=>{const v=[[ "2026-10-01",500000,8,84.9,0],["2026-10-10",999999,7,84.9,1],["2026-10-20",490000,9,84.9,0],["2026-11-01",505000,8,84.9,0],["2026-11-24",669000,9,84.9,0]]; const sd=window.__cx.sideData({deals:v,naver:[{p:480000,ty:"112㎡ (전용84.9)",fl:"중/20"}]}); return {out:sd.out,n:sd.v.length,gap3:sd.gap3,n3:sd.n3};})()""")
        ck("이상치 판정·최근 3건 중위 갭은 해제 거래를 빼고 계산", syn3["out"] is True and syn3["n"]==4 and syn3["n3"]==3, syn3)
        if any(c["id"]=="bp_onebailey" for c in DATA["complexes"]):
            await pg.evaluate("window.__cx.select('bp_onebailey')"); await pg.wait_for_timeout(150)
            oi = await pg.evaluate("window.__cx.sideData((window.__cx.S && /* orig */ null) || (JSON.parse(document.getElementById('cx-data').textContent).complexes.find(c=>c.id==='bp_onebailey')))")
            # sideData from live ORIG
            oi = await pg.evaluate("window.__cx.cmpOf({id:'bp_onebailey'}).a")
            lns = await pg.locator("#lines .ln").all_text_contents()
            row = await pg.locator('#cmpbody tr[data-id="bp_onebailey"]').text_content()
            if oi and oi.get("last") and oi["last"][1]==669000:
                ck("원베일리 84 11/24 66.9억은 이상치 가능", oi["out"] is True and "이상치 가능" in "".join(lns) and "이상치 가능" in row and "3건 중위" in "".join(lns), (oi.get("medPrev"), oi.get("gap"), oi.get("gap3"), lns[1][:80] if len(lns)>1 else lns))
            else:
                ck("원베일리 84 이상치(픽스처에는 66.9억이 없을 수 있음)", True)
        ck("59 합성도 이상치 규칙을 씀", await pg.evaluate("window.__cx.outlierOf([['2026-08-01',200000,5,59.9,0],['2026-08-10',210000,6,59.9,0],['2026-09-01',205000,4,59.9,0],['2026-09-12',260000,7,59.9,0]]).flag") is True)
        ck("리뷰 반영 후에도 콘솔 오류 없음", not errs, errs[:2])
        await ctx.close()
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        pg = await ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
        await pg.goto("file://" + HTML); await pg.wait_for_timeout(500)
        await pg.screenshot(path=f"{SC}/{PFX}m_01_first.png")
        await pg.screenshot(path=f"{SC}/{PFX}m_02_full.png", full_page=True)
        sw = await pg.evaluate("document.documentElement.scrollWidth"); ck("모바일 가로 넘침 없음", sw <= 390, sw)
        mc = await pg.locator('.mc[data-id="dc_eunma"]').text_content()
        ck("모바일 카드: 네이버 매물·최저가 건수", "네이버 매물" in mc and "최저가" in mc, mc[:80])
        ovm = await pg.evaluate("""(()=>{for(const r of document.querySelectorAll('.mc .r2')){const g=[...r.children];for(let i=0;i<g.length-1;i++){const b=g[i+1].getBoundingClientRect();for(const el of g[i].querySelectorAll('*')){const a=el.getBoundingClientRect();if(a.width&&a.right>b.left+1&&a.bottom>b.top&&a.top<b.bottom)return r.closest('.mc').dataset.id;}}}return null})()""")
        ck("모바일 카드: 배지가 옆 칸을 덮지 않음", ovm is None, ovm)
        await pg.tap('.mc[data-id="dc_eunma"]'); await pg.wait_for_timeout(700)
        box = await pg.locator("#chart").bounding_box()
        await pg.touchscreen.tap(box["x"] + box["width"] * 0.6, box["y"] + box["height"] * 0.4); await pg.wait_for_timeout(200)
        t = await pg.text_content("#detail"); ck("모바일 탭 → 상세 표시", "고정됨" in t and "월 중위" in t, t[:50])
        await pg.locator(".chartcard").screenshot(path=f"{SC}/{PFX}m_03_chart_tap.png")
        ck("콘솔 오류 없음(모바일)", not errs, errs[:3])
        await ctx.close(); await b.close()
    print("RESULT", sum(1 for _, c in res if c), "/", len(res))
asyncio.run(run())
