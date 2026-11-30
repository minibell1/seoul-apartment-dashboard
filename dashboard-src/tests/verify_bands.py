import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import pwlaunch as _pwl
import asyncio, datetime, json, sys
from pathlib import Path
from playwright.async_api import async_playwright
HERE="/workspace/seoul-dashboard"; URL="file://"+HERE+"/Seoul_Apartment_Dashboard.html"; URL=_os.environ.get("DASH_URL", URL); SC=HERE+"/screens"
res=[]
def ok(n,c,d=""):
    res.append(c); print(("PASS " if c else "FAIL ")+n+(" — "+str(d) if d else ""))

def iso(dn):
    return datetime.date.fromordinal(datetime.date(1970,1,1).toordinal()+dn).isoformat() if isinstance(dn,int) else dn

def add_months(d, k):
    y, m, day = d.year, d.month+k, d.day
    while m>12: m-=12; y+=1
    while m<1: m+=12; y-=1
    import calendar
    day=min(day, calendar.monthrange(y,m)[1])
    return datetime.date(y,m,day)

def expected_base_from_raw():
    """Independent of dashboard JS: walk ECOS daily decision steps."""
    raw=json.loads(Path(HERE+"/raw_rates/ecos_raw.json").read_text())
    daily=raw.get("daily_base") or json.loads(Path(HERE+"/raw_rates/ecos_base_daily.json").read_text())
    steps=[(datetime.date.fromisoformat(t), float(v)) for t,v in daily["steps"]]
    last=datetime.date.fromisoformat(daily["daily_last"])
    out=[]; start=None; last_hike=None
    for i in range(1,len(steps)):
        dv=steps[i][1]-steps[i-1][1]
        if dv>0:
            if start is None: start=steps[i][0]
            last_hike=steps[i][0]
        elif dv<0 and start is not None:
            out.append((start.isoformat(), last_hike.isoformat(), "hike", False))
            hs, he = last_hike+datetime.timedelta(days=1), steps[i][0]-datetime.timedelta(days=1)
            if hs<=he: out.append((hs.isoformat(), he.isoformat(), "hold", False))
            start=last_hike=None
    if start is not None:
        out.append((start.isoformat(), last_hike.isoformat(), "hike", last_hike>=last))
        hs=last_hike+datetime.timedelta(days=1)
        if hs<=last: out.append((hs.isoformat(), last.isoformat(), "hold", True))
    return out

async def main():
    exp=expected_base_from_raw()
    async with async_playwright() as p:
        b=await _pwl.launch(p)
        ctx=await b.new_context(viewport={"width":1440,"height":900},locale="ko-KR",timezone_id="Asia/Seoul")
        pg=await ctx.new_page(); errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_timeout(800)
        vals=await pg.evaluate("""()=>{
          const dn=s=>Math.round(Date.parse(s+'T00:00:00Z')/864e5);
          const r=s=>__dash.rateAtDay('base',dn(s),0);
          return {d0217:r('2025-02-17'), d0224:r('2025-02-24'), d0225:r('2025-02-25'),
                  d1113:r('2026-11-23'), d1126:r('2026-11-26')};
        }""")
        ok("2025-02-17·24는 인하 전 3.00%(결정일 2/25 이전)", vals["d0217"]==3 and vals["d0224"]==3, vals)
        ok("2025-02-25부터 2.75%(실제 결정일)", vals["d0225"]==2.75, vals)
        ok("2026-11-23은 3.00%, 11-26 인상 후 3.25%", vals["d1113"]==3 and vals["d1126"]==3.25, vals)

        bands=await pg.evaluate("__dash.risingBands('base',0).map(b=>({a:b.a0,b:b.b0,open:b.open,kind:b.kind}))")
        got=[(iso(b["a"]), iso(b["b"]), b["kind"], b["open"]) for b in bands]
        ok("기준금리 인상기·동결 구간이 ECOS 일별 원자료에서 독립 계산한 값과 같음", got==exp, {"got":got,"exp":exp})
        kinds={k for *_,k,__ in [(g[0],g[1],g[2],g[3]) for g in got]}
        ok("인상기와 동결(긴축 유지)이 모두 있음", "hike" in [g[2] for g in got] and "hold" in [g[2] for g in got], got)
        # 2021-08-26 hike through 2023-01-13 last hike, hold 2023-01-14~2024-10-10
        ok("2021-08 사이클이 인상기(첫~마지막 인상)와 동결로 나뉨",
           ("2021-08-26","2023-01-13","hike",False) in got and ("2023-01-14","2024-10-10","hold",False) in got, got)

        await pg.click('#periodSeg button[data-p="all"]'); await pg.wait_for_timeout(250)
        n=await pg.evaluate("document.querySelectorAll('#chart rect.rband').length")
        nr=await pg.evaluate("document.querySelectorAll('#rateChart rect.rband').length")
        ok("전체 기간: 가격 차트에 인상기·동결 음영이 원자료 구간 수만큼", n==len(exp), (n,len(exp)))
        ok("금리 패널에도 같은 수의 음영", nr==len(exp), (nr,len(exp)))
        shades=await pg.evaluate("""()=>{
          const rs=[...document.querySelectorAll('#chart rect.rband')];
          const by={};
          rs.forEach(r=>{by[r.getAttribute('data-kind')]=+r.getAttribute('fill-opacity');});
          const order=(()=>{const ch=document.querySelector('#chart svg');
            const ib=[...ch.querySelectorAll('rect.rband')].map(r=>[...ch.querySelectorAll('*')].indexOf(r));
            const ip=[...ch.querySelectorAll('path')].map(r=>[...ch.querySelectorAll('*')].indexOf(r));
            return {firstBand:Math.min(...ib), firstPath:Math.min(...ip), pe:rs.every(r=>r.getAttribute('pointer-events')==='none')};
          })();
          return {by, order};
        }""")
        ok("인상기가 동결보다 진하고, 선 뒤·포인터 통과",
           shades["by"].get("hike",0)>shades["by"].get("hold",1) and shades["order"]["firstBand"]<shades["order"]["firstPath"] and shades["order"]["pe"],
           shades)
        leg=await pg.inner_text("#bandLeg")
        ok("범례에 인상기·동결(긴축 유지) 표기", "인상기" in leg and "동결(긴축 유지)" in leg, leg)

        await pg.click("#rateBand"); await pg.wait_for_timeout(150)
        ok("음영 해제 시 양 차트에서 제거",
           await pg.evaluate("document.querySelectorAll('#chart rect.rband, #rateChart rect.rband').length")==0)
        await pg.click("#rateBand"); await pg.wait_for_timeout(150)
        ok("음영 다시 켜면 복구", await pg.evaluate("document.querySelectorAll('#chart rect.rband').length")==len(exp))

        await pg.evaluate("document.getElementById('rateOn').click()"); await pg.wait_for_timeout(150)
        ok("금리 패널 OFF면 음영도 사라짐", await pg.evaluate("document.querySelectorAll('#chart rect.rband').length")==0
           and not await pg.is_visible("#rateBand"))
        await pg.evaluate("document.getElementById('rateOn').click()"); await pg.wait_for_timeout(150)

        sh=await pg.evaluate("""()=>{
          const z=__dash.risingBands('base',0).find(b=>b.kind==='hike');
          const s=__dash.risingBands('base',6).find(b=>b.kind==='hike');
          return {z0:z.a0, sA:s.a, s0:s.a0, kind:s.kind};
        }""")
        ok("시차 6개월이면 인상기·동결 음영도 6개월 이동(원 날짜 a0·종류 유지)",
           iso(sh["s0"])==iso(sh["z0"]) and iso(sh["sA"])>iso(sh["z0"]) and iso(sh["sA"])[:7]=="2018-05" and sh["kind"]=="hike", sh)

        await pg.click("#rateSeg button[data-r=ktb3]"); await pg.wait_for_timeout(200)
        meta=await pg.inner_text("#rateMeta")
        ok("국고채 상승기 규칙이 근사치·국소 저점·고점으로 명시", "근사치" in meta and "저점" in meta and "고점" in meta, meta[200:500])
        mk=await pg.evaluate("document.querySelectorAll('#chart rect.rband').length")
        kinds_m=await pg.evaluate("[...document.querySelectorAll('#chart rect.rband')].map(r=>r.getAttribute('data-kind'))")
        ok("국고채 선택 시 근사치 상승 음영이 그려짐", mk>=1 and all(k=="market" for k in kinds_m), (mk,kinds_m))
        # no 1-2 month stub: all market bands >= 3 months
        lens=await pg.evaluate("""()=>__dash.risingBands('ktb3',0).map(b=>Math.round((b.b0-b.a0)/30.4)+1)""")
        # more reliable month span via dates
        spans=await pg.evaluate("""()=>__dash.risingBands('ktb3',0).map(b=>{
          const A=new Date(b.a0*864e5), B=new Date(b.b0*864e5);
          return (B.getUTCFullYear()-A.getUTCFullYear())*12+(B.getUTCMonth()-A.getUTCMonth())+1;
        })""")
        ok("국고채 음영은 모두 3개월 이상", all(n>=3 for n in spans), spans)
        await pg.click("#rateSeg button[data-r=base]")

        det=await pg.locator(".detail").bounding_box()
        ok("1440×900에서 상세영역이 차트 바로 아래(상단이 대략 화면 안)", det["y"]<900, det)

        # 0.00 bug + period labels + badge
        await pg.click("#rateCorr summary"); await pg.wait_for_timeout(250)
        body=await pg.inner_text("#rateCorrBody")
        meta=await pg.inner_text("#rateMeta")
        # 2021-07~2022-12 Pearson should not be 0.00; either a number or –
        import re
        # find the 2021 row from the table via JS
        row=await pg.evaluate("""()=>{
          const trs=[...document.querySelectorAll('.rtab tr')];
          const tr=trs.find(t=>t.textContent.includes('2021-07'));
          return tr?tr.innerText:null;
        }""")
        ok("표본이 부족한 칸을 0.00으로 표시하지 않음(2021-07 행)",
           row and "0.00" not in row.replace("-0.00",""), row)
        # n=18 should now have a real Pearson (minN=12)
        ok("2021-07~2022-12 행은 계산된 Pearson 또는 – (null이 0.00이 아님)",
           row and (("−" in row or "-" in row or re.search(r"-?\d\.\d\d", row)) and "0.00" not in row), row)
        st18=await pg.evaluate("__dash.corrStats('base',0,'d12','2021-07','2022-12')")
        ok("n=18 구간에도 대략적 n_eff를 계산(약 4)",
           st18 and st18["n"]==18 and st18.get("ci") is None and st18.get("neff") is not None and 3<=st18["neff"]<=6, st18)
        thin=await pg.evaluate("""()=>{
          const trs=[...document.querySelectorAll('.rtab tbody tr')];
          const tr=trs.find(t=>t.textContent.includes('2021-07'));
          if(!tr) return null;
          const td=tr.querySelector('td');
          const cs=getComputedStyle(td);
          const note=(tr.querySelector('.rthinnote')||{}).textContent||'';
          const others=trs.filter(t=>t!==tr && !t.textContent.includes('비중첩') && t.classList.contains('rthin')).map(t=>t.innerText.slice(0,40));
          const normal=trs.find(t=>t.textContent.includes('전체'));
          const ncolor=normal?getComputedStyle(normal.querySelector('td')).color:null;
          return {cls:tr.className, note, opacity:cs.opacity, color:cs.color, ncolor, others, neff:(tr.cells[5]||{}).textContent};
        }""")
        ok("n<24이거나 CI가 없으면 행을 흐리게 하고 유효표본 주석을 붙임",
           thin and "rthin" in thin["cls"] and "n=18" in thin["note"] and "유효표본 약 4" in thin["note"] and "판단하기엔 부족" in thin["note"]
           and float(thin["opacity"])<1 and thin["color"]!=thin["ncolor"] and not thin["others"], thin)
        ok("요약과 표의 기간 시작이 같고 52주 변화율 시작(2013-05)을 씀",
           "2013-05~" in meta and "2012-05~" not in meta.split("주 비교")[-1][:80] and "2013-05~" in body, (meta[meta.find("주 비교"):meta.find("주 비교")+80] if "주 비교" in meta else meta[-200:], "2013-05~" in body))
        ok("비중첩 연간 행이 시작월 범위(최소~최대·중앙값)를 보여 줌",
           "중앙값" in body and "시작월" in body, body[body.find("비중첩"):body.find("비중첩")+120] if "비중첩" in body else body[-200:])

        # mortgage badge: 6m CI excludes 0
        await pg.click("#rateSeg button[data-r=mortgage]"); await pg.wait_for_timeout(300)
        badge=await pg.evaluate("(document.querySelector('.rbadge')||{}).textContent")
        ok("주담대처럼 CI가 0을 제외하면 배지가 '다중비교 미보정, 참고용'",
           badge=="다중비교 미보정, 참고용", badge)
        await pg.click("#rateSeg button[data-r=base]"); await pg.wait_for_timeout(200)
        badge2=await pg.evaluate("(document.querySelector('.rbadge')||{}).textContent")
        ok("기준금리(CI가 0을 포함)는 '유의하지 않음' 배지",
           "유의하지 않음" in (badge2 or ""), badge2)

        await pg.click('#periodSeg button[data-p="all"]')
        await pg.locator(".chartcard").screenshot(path=SC+"/40_bands_desktop_all.png")
        await pg.evaluate("document.getElementById('rateCorr').open=true")
        await pg.evaluate("window.scrollTo(0, document.getElementById('rateCorr').getBoundingClientRect().top+scrollY-20)")
        await pg.locator("#rateCorr").screenshot(path=SC+"/43_corr_desktop.png")
        await pg.locator(".rtwrap").screenshot(path=SC+"/47_corr_thin_desktop.png")

        mc=await b.new_context(viewport={"width":390,"height":844},is_mobile=True,has_touch=True,device_scale_factor=2,locale="ko-KR",timezone_id="Asia/Seoul")
        m=await mc.new_page(); merr=[]; m.on("pageerror",lambda e:merr.append(str(e)))
        await m.goto(URL); await m.wait_for_timeout(700)
        ok("390px 기본: 금리 패널·음영 꺼짐(접힘)", not await m.is_checked("#rateOn") and
           await m.evaluate("document.querySelectorAll('#chart rect.rband').length")==0)
        # empty space below detail: no hidden placeholder rows
        empty=await m.evaluate("""()=>{
          const d=document.getElementById('detail');
          const last=[...d.children].pop();
          const hidden=[...d.querySelectorAll('.drow')].filter(e=>getComputedStyle(e).visibility==='hidden').length;
          const gap=d.getBoundingClientRect().bottom - last.getBoundingClientRect().bottom;
          return {hidden, gap:Math.round(gap), h:Math.round(d.getBoundingClientRect().height), rows:d.querySelectorAll('.dgrid .drow').length};
        }""")
        ok("390px: 상세영역 아래 빈 자리(숨긴 행) 없음", empty["hidden"]==0 and empty["gap"]<=8 and empty["rows"]==6, empty)
        await m.click("#rateOn"); await m.wait_for_timeout(200)
        await m.click('#periodSeg button[data-p="all"]'); await m.wait_for_timeout(250)
        nb=await m.evaluate("document.querySelectorAll('#chart rect.rband').length")
        ok("390px: 패널을 켜면 전체 기간 음영이 원자료 구간 수만큼", nb==len(exp), (nb,len(exp)))
        sw=await m.evaluate("[document.documentElement.scrollWidth,innerWidth]")
        ok("390px: 가로 넘침 없음", sw[0]==sw[1], sw)
        await m.click("#rateCorr summary"); await m.wait_for_timeout(200)
        hint=await m.evaluate("(()=>{const e=document.querySelector('.rscrollhint'); return e&&getComputedStyle(e).display!=='none'&&e.textContent.includes('옆으로 밀어')})()")
        ok("390px: 상관 표 가로 스크롤 안내가 보임", hint)
        # curve vs paragraph overlap
        ov=await m.evaluate("""()=>{
          const c=document.querySelector('.rcurve');
          const p=c && c.nextElementSibling;
          if(!c||!p) return null;
          const a=c.getBoundingClientRect(), b=p.getBoundingClientRect();
          return {gap:Math.round(b.top-a.bottom), ch:Math.round(a.height), overlap:b.top<a.bottom-1};
        }""")
        ok("390px: 시차 곡선 범례가 아래 설명과 겹치지 않음", ov and not ov["overlap"] and ov["gap"]>=0, ov)
        await m.evaluate("window.scrollTo(0, document.querySelector('.chartcard').getBoundingClientRect().top+window.scrollY-8)")
        await m.wait_for_timeout(150)
        await m.locator(".chartcard").screenshot(path=SC+"/41_bands_mobile_all.png")
        await m.evaluate("window.scrollTo(0, document.getElementById('rateCorr').getBoundingClientRect().top+scrollY-8)")
        await m.locator("#rateCorr").screenshot(path=SC+"/44_corr_mobile.png")
        await m.locator(".rtwrap").screenshot(path=SC+"/48_corr_thin_mobile.png")
        await m.evaluate("window.scrollTo(0, document.getElementById('detail').getBoundingClientRect().top+scrollY-8)")
        await m.locator("#detail").screenshot(path=SC+"/45_detail_mobile.png")
        ok("390px JS 오류 없음", not merr, merr)
        ok("데스크톱 JS 오류 없음", not errs, errs)
        await b.close()
    print("TOTAL",len(res),"FAIL",res.count(False)); sys.exit(0 if all(res) else 1)
asyncio.run(main())
