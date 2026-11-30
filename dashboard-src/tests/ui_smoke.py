#!/usr/bin/env python3
"""헤드리스 화면 점검(1440px·390px, 약 20초). 대상: 기본 = 작업 폴더 HTML, 인자로 다른 파일/URL(게시 주소) 가능.
  python3 tests/ui_smoke.py
  python3 tests/ui_smoke.py publish/index.html
  python3 tests/ui_smoke.py https://minibell1.github.io/seoul-apartment-dashboard/
확인: JS/콘솔 오류 0 · 제목·기준일 = 내장 자료 · 메인 차트·선·음영 · 상세 영역(차트 밖, 고정 높이, 호버로 내용 변경) ·
      금리 패널·상관표 · 연속 상승/하락 패널 · 비교표 · 52주 히트맵 · 기간 버튼 · 대표단지 링크 · 가로 넘침 없음(390px)"""
import os, sys, json, re
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from update import launch_browser
tgt = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "Seoul_Apartment_Dashboard.html")
URL = tgt if re.match(r"https?://|file://", tgt) else "file://" + os.path.abspath(tgt)
SHOTS = os.environ.get("SHOTS", "/tmp/ui_smoke"); os.makedirs(SHOTS, exist_ok=True)
RES = []
def ok(n, c, d=""): RES.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (f" — {d}" if d else ""), flush=True)
with sync_playwright() as p:
    b = launch_browser(p)
    for name, vp, mob in (("1440", {"width": 1440, "height": 1000}, False), ("390", {"width": 390, "height": 844}, True)):
        ctx = b.new_context(viewport=vp, is_mobile=mob, has_touch=mob, device_scale_factor=2 if mob else 1, locale="ko-KR", timezone_id="Asia/Seoul")
        if URL.startswith("file://"): ctx.route("**/*", lambda r: r.abort() if not r.request.url.startswith("file:") else r.continue_())
        pg = ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and not m.text.startswith("Failed to load resource") else None)
        pg.on("response", lambda r: errs.append(f"HTTP {r.status} {r.url}") if r.status >= 400 and not r.url.endswith("favicon.ico") else None)
        pg.goto(URL, wait_until="load"); pg.wait_for_timeout(900)
        data = pg.evaluate("JSON.parse(document.getElementById('dashboard-data').textContent)")
        rates = pg.evaluate("JSON.parse(document.getElementById('rates-data').textContent)")
        title = pg.title()
        ok(f"{name}: 제목에 기준일 {data['weekly']['last']}", f"주간 {data['weekly']['last']} 기준" in title, title)
        ok(f"{name}: 자료 57개 지역·{data['weekly']['count']}주·금리 4종", len(data["regions"]) == 57 and len(data["dates"]) == data["weekly"]["count"] and len(rates["series"]) == 4)
        st = pg.locator("#stamps").inner_text()
        ok(f"{name}: 상단 기준일 표시", data["weekly"]["last"] in st or data["weekly"]["last"].replace("-", ".") in st, st[:80].replace("\n", " "))
        nlines = pg.evaluate("document.querySelectorAll('#chart svg path').length")
        ok(f"{name}: 메인 차트 선", nlines >= 3, f"path {nlines}")
        nb = pg.evaluate("document.querySelectorAll('#chart rect.rband').length")
        pg.locator("#periodSeg button").last.click(); pg.wait_for_timeout(400)
        nb_all = pg.evaluate("document.querySelectorAll('#chart rect.rband').length")
        if not mob: ok(f"{name}: 금리 인상기·동결 음영(전체 기간)", nb_all >= 3, f"기본 기간 {nb} / 전체 {nb_all}")
        cb = pg.locator("#chart").bounding_box(); db = pg.locator("#detail").bounding_box()
        ok(f"{name}: 상세 영역은 차트 밖(아래)", db and cb and db["y"] >= cb["y"] + cb["height"] - 1, f"chart y{cb['y']:.0f}+{cb['height']:.0f}, detail y{db['y']:.0f}")
        h0 = db["height"]; t0 = pg.locator("#detail").inner_text()
        svg = pg.locator("#chart svg").first.bounding_box()
        if mob: pg.touchscreen.tap(svg["x"] + svg["width"] * 0.6, svg["y"] + svg["height"] * 0.5)
        else: pg.mouse.move(svg["x"] + svg["width"] * 0.6, svg["y"] + svg["height"] * 0.5)
        pg.wait_for_timeout(300)
        h1 = pg.locator("#detail").bounding_box()["height"]; t1 = pg.locator("#detail").inner_text()
        if not mob: ok(f"{name}: 호버 시 상세 내용 변경·높이 고정", t1 != t0 and abs(h1 - h0) < 1, f"{h0:.0f}→{h1:.0f}px")
        else: ok(f"{name}: 탭 시 상세 내용 표시", len(t1) > 20)
        ok(f"{name}: 금리 패널", pg.locator("#ratePanel").count() == 1 and pg.locator("#rateCorrBody").count() == 1)
        ok(f"{name}: 연속 상승/하락 패널", len(pg.locator("#streak").inner_text()) > 20)
        rows = pg.evaluate("document.querySelectorAll('#tbl tbody tr').length")
        ok(f"{name}: 비교표 행", rows >= 10, rows)
        cells = pg.evaluate("document.querySelectorAll('#heat .hc').length")
        ok(f"{name}: 52주 히트맵", cells >= 52, cells)
        a = pg.locator("a.xlink")
        ok(f"{name}: 대표단지 링크", a.count() == 1 and a.get_attribute("href") == "./complexes.html" and a.is_visible())
        sw = pg.evaluate("document.documentElement.scrollWidth"); ok(f"{name}: 가로 넘침 없음", sw <= vp["width"] + 1, f"scrollWidth {sw}")
        pg.screenshot(path=f"{SHOTS}/{name}_first.png"); pg.screenshot(path=f"{SHOTS}/{name}_full.png", full_page=True)
        ok(f"{name}: JS/콘솔 오류 0", not errs, "; ".join(errs[:3]))
        ctx.close()
    b.close()
print(f"TOTAL {len(RES)} FAIL {RES.count(False)}  (화면: {SHOTS})"); sys.exit(1 if False in RES else 0)
