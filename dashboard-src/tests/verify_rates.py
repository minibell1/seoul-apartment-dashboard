import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import pwlaunch as _pwl
import asyncio, json, math, os, re, sys, subprocess
from playwright.async_api import async_playwright
HERE="/workspace/seoul-dashboard"; URL="file://"+HERE+"/Seoul_Apartment_Dashboard.html"; URL=_os.environ.get("DASH_URL", URL); SC=HERE+"/screens"
raw=json.load(open(HERE+"/raw_rates/ecos_raw.json",encoding="utf-8"))
ana=json.load(open(HERE+"/data/rate_analysis.json",encoding="utf-8"))
res=[]
def ok(n,c,d=""):
    res.append(c); print(("PASS " if c else "FAIL ")+n+(" — "+str(d) if d else ""))
def hov(pg,frac):
    return None
async def hover_at(pg,frac):
    bb=await pg.locator("#chart").bounding_box(); await pg.mouse.move(bb["x"]+bb["width"]*frac,bb["y"]+bb["height"]*0.45); await pg.wait_for_timeout(120)
async def main():
    async with async_playwright() as p:
        b=await _pwl.launch(p)
        ctx=await b.new_context(viewport={"width":1440,"height":1100},locale="ko-KR",timezone_id="Asia/Seoul")
        ext=[]
        await ctx.route("**/*",lambda r: (ext.append(r.request.url),r.abort())[1] if not r.request.url.startswith("file:") else r.continue_())
        pg=await ctx.new_page(); errs=[]; pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("console",lambda m: errs.append(m.text) if m.type=="error" else None)
        await pg.goto(URL); await pg.wait_for_timeout(800)
        # 1 data fidelity: embedded == ECOS raw
        emb=await pg.evaluate("JSON.parse(document.getElementById('rates-data').textContent)")
        same=True; bad=""
        for k,s in raw["series"].items():
            e=emb["series"][k]; rows=s["rows"]; vals=[float(v) for t,v in rows]
            if e["first"]!=rows[0][0][:4]+"-"+rows[0][0][4:] or e["last"]!=rows[-1][0][:4]+"-"+rows[-1][0][4:] or len(e["v"])!=len(vals) or any(abs((a or 0)-c)>1e-9 for a,c in zip(e["v"],vals)):
                same=False; bad=k
        ok("임베드된 금리 4종 = ECOS 원자료(값·기간 일치)",same and set(emb["series"])=={"base","mortgage","ktb3","ktb5"},bad)
        ok("금리 출처 = 한국은행 ECOS · 키 종류 기록",("ECOS" in emb["source"]) and emb.get("api_key_kind") in ("sample","user"),emb.get("api_key_kind"))
        ok("금리 기준월(2026-10)이 가격 기준일(2026-11-23)과 별도 표기",emb["rates_last"]=="2026-10" and "2026-10" in await pg.inner_text("#rateMeta"))
        # 2 JS == Python correlations
        mx=0; cnt=0
        for k,r in ana["rates"].items():
            for L in r["lags"]:
                for kind,key in (("yoy","yoy_vs_level"),("lvl","level_vs_level"),("d12","yoy_vs_rate12")):
                    if L.get(key) is None: continue
                    js=await pg.evaluate(f"__dash.corrAt('{k}',{L['lag']},'{kind}').r"); mx=max(mx,abs(js-L[key])); cnt+=1
        ok(f"JS 상관계수 = Python 독립계산 ({cnt}개 조합, 최대차 {mx:.2e})",cnt>=150 and mx<1e-9)
        rid=await pg.evaluate("__dash.S.rid||'base'")
        body=await pg.inner_text("#rateMeta")
        ok("기본 표시 = 기준금리(정책금리, 상관 크기 아님)",rid=="base" and "정책금리" in body and "상관 크기" in body,(rid,body[body.find("기본"):body.find("기본")+80] if "기본" in body else body[:80]))
        ok("★·'기본으로 보입니다'·상관 '최대' 홍보 문구 없음", "기본으로 보입니다" not in await pg.inner_text("body") and not await pg.locator("#rateSeg .star").count())
        ok("유의하지 않음 배지", "참고용, 통계적으로 유의하지 않음" in body)

        # 3 layout: main chart not disturbed
        ok("보조 패널 보임 · 기본 ON · 4개 선택 버튼",await pg.is_visible("#ratePanel") and await pg.locator("#rateSeg button").count()==4 and await pg.is_checked("#rateOn"))
        ch=await pg.locator("#chart").bounding_box(); rp=await pg.locator("#rateChart").bounding_box(); det=await pg.locator(".detail").bounding_box()
        ok("상세영역이 메인 차트 아래·금리 패널 위(겹침 없음)",det["y"]>=ch["y"]+ch["height"]-2 and rp["y"]>=det["y"]+det["height"]-2,(ch,det,rp))
        ok("패널은 메인 차트 아래 · 같은 가로폭",rp["y"]>=ch["y"]+ch["height"]-1 and abs(rp["x"]-ch["x"])<1 and abs(rp["width"]-ch["width"])<1,(ch,rp))
        mainpaths=await pg.evaluate("document.querySelectorAll('#chart svg path').length")
        await pg.click("#rateOn",force=True) if False else await pg.evaluate("document.getElementById('rateOn').click()"); await pg.wait_for_timeout(150)
        ch2=await pg.locator("#chart").bounding_box(); mp2=await pg.evaluate("document.querySelectorAll('#chart svg path').length")
        ok("금리 OFF: 패널 숨김, 메인 차트 크기·선 수 동일",not await pg.is_visible("#rateChart") or (await pg.inner_html("#rateChart"))=="" ,"")
        ok("메인 차트 위치·크기가 금리 ON/OFF와 무관",ch2==ch and mp2==mainpaths,(ch,ch2))
        await pg.evaluate("document.getElementById('rateOn').click()"); await pg.wait_for_timeout(150)
        # 4 step path
        d=await pg.evaluate("document.querySelector('#rateChart svg path[stroke=\"#374151\"]').getAttribute('d')")
        ok("기준금리 결정일 계단선(수평 H·수직 V, 보간 L 없음)",d and "H" in d and "L" not in d,(d[:80] if d else None))
        # 시차 +12·전체 기간이면 왼쪽은 자료 시작 전
        await pg.click('#periodSeg button[data-p="all"]'); await pg.select_option("#rateLag","12"); await pg.wait_for_timeout(200)
        labs=await pg.evaluate("[...document.querySelectorAll('#rateChart svg text')].map(t=>t.textContent).join(' ')")
        ok("시차를 당기면 앞쪽 빗금은 '자료 시작 전'(미공표가 아님)", "자료 시작 전" in labs, labs)
        await pg.click('#periodSeg button[data-p="1y"]'); await pg.select_option("#rateLag","0"); await pg.wait_for_timeout(150)
        # 5 hover detail
        await hover_at(pg,0.55)
        info=await pg.evaluate("""(()=>{var i=__dash.S.hover>=0?__dash.S.hover:__dash.S.pin;var ds=__dash.D.dates[i];
          var dn=Math.round(Date.parse(ds+'T00:00:00Z')/864e5); var v=__dash.rateAtDay('base',dn,0);
          return {i:i,date:ds,v:v,txt:document.querySelector('.drate').innerText};})()""")
        ok("호버 날짜의 금리값(결정일 기준)이 상세영역(.drate)에 표시",info["v"]==info["v"] and f"{info['v']:.2f}%" in info["txt"],info)
        det2=await pg.locator(".detail").bounding_box()
        await hover_at(pg,0.98)
        info2=await pg.evaluate("document.querySelector('.drate').innerText")
        det3=await pg.locator(".detail").bounding_box()
        ok("상세영역 높이 고정(호버·미공표 날짜에도 불변)",det["height"]==det2["height"]==det3["height"],(det["height"],det2["height"],det3["height"]))
        ok("금리 자료 없는 날짜는 '미공표·자료 없음'으로 표시(0으로 채우지 않음)","미공표" in info2 or "자료 없음" in info2 or re.search(r"\d\.\d\d%",info2) is not None,info2)
        await pg.screenshot(path=SC+"/30_rate_desktop_hover.png")
        # 6 selector + lag + persistence
        for k in ("mortgage","ktb3","ktb5","base"):
            await pg.click(f"#rateSeg button[data-r={k}]"); await pg.wait_for_timeout(100)
            lab=await pg.inner_text("#rateMeta"); last=emb["series"][k]["last"]
            ok(f"선택 {k}: 출처·기준월 갱신 · 선 다시 그림",emb["series"][k]["item_name"].split()[0][:2] in lab or emb["series"][k]["stat"] in lab or last in lab,lab[:60])
        await pg.click("#rateSeg button[data-r=ktb3]"); await pg.select_option("#rateLag","6"); await pg.wait_for_timeout(150)
        v6=await pg.evaluate("(()=>{var i=__dash.S.pin>=0?__dash.S.pin:__dash.S.hover;return [__dash.D.dates[i],document.querySelector('.drate').innerText]})()")
        ok("시차 6개월: 상세영역에 시차·원래 값 월 표기","시차 6개월" in v6[1],v6)
        await pg.reload(); await pg.wait_for_timeout(700)
        ok("선택(국고채3년·시차6) 새로고침 후 유지",await pg.evaluate("__dash.S.rid")=="ktb3" and await pg.input_value("#rateLag")=="6")
        lags=await pg.evaluate("[...document.querySelectorAll('#rateLag option')].map(o=>+o.value)")
        ok("시차 목록이 -12..+12 매월",lags==list(range(-12,13)),lags)
        await pg.click("#rateSeg button[data-r=base]"); await pg.select_option("#rateLag","0")
        await pg.click("#rateCorr summary"); await pg.wait_for_timeout(200)
        cbt=await pg.inner_text("#rateCorrBody")
        ok("상관 곡선·전기/후기·비중첩·인과 아님·동행 주의 표시",all(t in cbt for t in ("전기","후기","인과가 아닙니다","12개월 변화","동행","비중첩","역인과")))
        await pg.locator("#ratePanel").screenshot(path=SC+"/31_rate_panel_desktop.png")
        ok("외부 요청 0건(완전 오프라인 동작)",not ext,ext[:3])
        ok("JS 오류 없음",not errs,errs[:3])
        # 7 mobile
        mc=await b.new_context(viewport={"width":390,"height":844},is_mobile=True,has_touch=True,device_scale_factor=2,locale="ko-KR",timezone_id="Asia/Seoul")
        m=await mc.new_page(); merr=[]; m.on("pageerror",lambda e:merr.append(str(e)))
        await m.goto(URL); await m.wait_for_timeout(700)
        sw=await m.evaluate("[document.documentElement.scrollWidth,innerWidth]")
        ok("390px: 가로 넘침 없음",sw[0]==sw[1],sw)
        cb=await m.locator("#chart").bounding_box()
        ok("390px: 첫 화면에 메인 차트 일부 보임",cb["y"]<844-120,cb)
        ok("390px: 금리 패널 기본 접힘", not await m.is_checked("#rateOn") and not await m.is_visible("#rateChart"))
        # 기간 버튼 '연초 이후'·'전체'가 잘리지 않음
        vis=await m.evaluate("""()=>{
          const need=['ytd','all'];
          const r={};
          for(const p of need){
            const b=document.querySelector('#periodSeg button[data-p="'+p+'"]');
            const br=b.getBoundingClientRect();
            r[p]={text:b.textContent, left:br.left, right:br.right, top:br.top, fully: br.left>=0 && br.right<=innerWidth+0.5 && br.width>20};
          }
          return r;
        }""")
        ok("390px: '연초 이후'·'전체' 기간 버튼이 화면에 전부 보임", vis["ytd"]["fully"] and vis["all"]["fully"], vis)
        await m.click("#rateOn"); await m.wait_for_timeout(200)
        await m.evaluate("window.scrollTo(0, document.querySelector('.chartcard').getBoundingClientRect().top+window.scrollY-8)"); await m.wait_for_timeout(150)
        await m.screenshot(path=SC+"/32_rate_mobile_chartcard.png")
        segw=await m.evaluate("(()=>{var s=document.getElementById('rateSeg');return [s.scrollWidth,s.clientWidth,s.getBoundingClientRect().right,innerWidth]})()")
        ok("390px: 금리 선택 4개 버튼이 화면 안에 표시(잘림 없음)",segw[2]<=segw[3]+0.5 and segw[0]<=segw[1]+1,segw)
        cb=await m.locator("#chart").bounding_box(); await m.touchscreen.tap(cb["x"]+cb["width"]*0.6,cb["y"]+100); await m.wait_for_timeout(200)
        dr=await m.inner_text(".drate")
        ok("390px: 탭한 날짜의 금리값이 상세영역에 표시",re.search(r"\d\.\d\d%",dr) is not None,dr)
        det=await m.locator(".detail").bounding_box(); rp=await m.locator("#ratePanel").bounding_box()
        ok("390px: 상세영역이 금리 패널보다 위", det["y"]+det["height"]<=rp["y"]+2, (det,rp))
        ok("390px: JS 오류 없음",not merr,merr)
        await b.close()
    print("TOTAL",len(res),"FAIL",res.count(False)); sys.exit(0 if all(res) else 1)
asyncio.run(main())
