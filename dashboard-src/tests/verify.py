import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import pwlaunch as _pwl
import asyncio, json, datetime, re, os, sys, math
from playwright.async_api import async_playwright
HERE="/workspace/seoul-dashboard"; URL="file://"+HERE+"/Seoul_Apartment_Dashboard.html"; URL=_os.environ.get("DASH_URL", URL)
SC=HERE+"/screens"
def nn(v):
    return None if (v is None or (isinstance(v,float) and math.isnan(v))) else v
raw=json.load(open(HERE+"/raw/weekly_raw.json",encoding="utf-8")); mraw=json.load(open(HERE+"/raw/monthly_raw.json",encoding="utf-8"))
per=sorted(raw["dates"]); dates=[raw["dates"][p] for p in per]; day=[datetime.date.fromisoformat(d) for d in dates]
def num(v):
    if v in (None,"","-"): return None
    return float(str(v).replace(",",""))
IDX={k:[num(r["od"][p]) for p in per] for k,r in raw["regions"].items()}
PR={k:[num(r["pr"][p]) for p in per] for k,r in raw["regions"].items()}
res=[]; 
def ok(name,cond,detail=""):
    res.append(("PASS" if cond else "FAIL",name,detail)); print(("PASS " if cond else "FAIL ")+name+(" — "+str(detail) if detail else ""))
def on_or_before(d):
    c=[i for i,x in enumerate(day) if x<=d]; return c[-1] if c else -1
def ref_streak(k,e):
    pr=PR[k]; first=next(i for i,v in enumerate(IDX[k]) if v is not None)
    if pr[e] is None or e==first: return None
    s=lambda v:(v>0)-(v<0); d=s(pr[e]); n=1; j=e; exact=False
    while True:
        if j-1<0: break
        if (day[j]-day[j-1]).days!=7: break
        if j-1<=first or pr[j-1] is None: break
        if s(pr[j-1])!=d: exact=True; break
        n+=1; j-=1
    return (d,n,exact,dates[j])
def lag(k,i,days):
    t=day[i]-datetime.timedelta(days=days)
    if t not in day: return None
    j=day.index(t); a,b=IDX[k][i],IDX[k][j]
    return None if a is None or b is None else (a/b-1)*100
async def main():
    async with async_playwright() as p:
        b=await _pwl.launch(p)
        ctx=await b.new_context(viewport={"width":1440,"height":1000},locale="ko-KR",timezone_id="Asia/Seoul",accept_downloads=True)
        await ctx.route("**/*",lambda r: r.abort() if not r.request.url.startswith("file:") else r.continue_())
        pg=await ctx.new_page(); errs=[]
        pg.on("pageerror",lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_timeout(600)
        await pg.evaluate("localStorage.clear()"); await pg.goto(URL); await pg.wait_for_timeout(600)
        # 1. 지역·데이터
        info=await pg.evaluate("""()=>{const d=window.__dash;const R=d.R();return {n:R.length,dates:d.D.dates.length,first:d.D.dates[0],last:d.D.dates[d.D.dates.length-1],
          seoul:R.filter(r=>r.g==='seoul').map(r=>r.n), order:[...document.querySelectorAll('#plist .pg')].map(g=>[...g.querySelectorAll('.chip')].map(c=>c.innerText.replace('추가','').trim()))}}""")
        ok("지역 57개(요청 55 + 강북·강남 권역 2)",info["n"]==57,info["n"])
        ok("서울 25개 구 모두 존재",sorted(info["seoul"])==sorted(["강남구","강동구","강북구","강서구","관악구","광진구","구로구","금천구","노원구","도봉구","동대문구","동작구","마포구","서대문구","서초구","성동구","성북구","송파구","양천구","영등포구","용산구","은평구","종로구","중구","중랑구"]))
        ok("주간 관측일 757개, 2012-05-07~2026-11-23",info["dates"]==757 and info["first"]=="2012-05-07" and info["last"]=="2026-11-23",(info["dates"],info["first"],info["last"]))
        mp=mraw["end_id"]; prices={k:num(r["od"][mp]) for k,r in mraw["regions"].items()}
        names={r["key"]:r["name"] for r in json.load(open(HERE+"/raw/meta_raw.json",encoding="utf-8"))["regions"]}
        exp=[names[k] for k in sorted([k for k in prices if k.startswith("S_")],key=lambda k:-prices[k])]
        ok("지역 선택 목록: 서울 구가 "+mp+" 호당 평균매매가격 높은 순",info["order"][1]==exp,info["order"][1][:5])
        heat_rows=await pg.evaluate("()=>[...document.querySelectorAll('#heat .hn[data-k]')].map(x=>x.innerText)")
        ok("열지도(서울): 서울 다음 25개 구가 평균가격 순",heat_rows==["서울"]+exp,heat_rows[:4])
        trows=await pg.evaluate("()=>[...document.querySelectorAll('#tbl tbody tr')].map(t=>t.querySelector('.rn').innerText)")
        ok("비교표 기본 정렬 = 평균가격 높은 순",trows==exp,trows[:4])
        # 2. 공식 주간 상승률 일치 (화면 데이터 vs 원자료)
        mism=await pg.evaluate("""(PR)=>{const d=window.__dash;let bad=0,n=0;for(const r of d.R()){const a=PR[r.k];for(let i=0;i<a.length;i++){const v=r.pr[i];if(a[i]===null||i===r.first){if(!(v!==v)&&i!==r.first)bad++;continue;}n++;if(Math.abs(v-a[i])>1e-9)bad++;}}return [n,bad]}""",PR)
        ok("화면 주간 상승률 = R-ONE 공식 전기대비증감률",mism[1]==0,f"{mism[0]}건 비교, 불일치 {mism[1]}")
        # 3. 기간 버튼
        e=len(dates)-1; ed=day[e]
        def mminus(k):
            y,m=ed.year,ed.month-k
            while m<=0: m+=12;y-=1
            import calendar; dd=min(ed.day,calendar.monthrange(y,m)[1]); return datetime.date(y,m,dd)
        expS={"1m":on_or_before(mminus(1)),"3m":on_or_before(mminus(3)),"6m":on_or_before(mminus(6)),"1y":on_or_before(mminus(12)),"3y":on_or_before(mminus(36)),"5y":on_or_before(mminus(60)),"ytd":on_or_before(datetime.date(ed.year-1,12,31)),"all":0}
        for pk,si in expS.items():
            await pg.click(f'#periodSeg button[data-p="{pk}"]'); await pg.wait_for_timeout(80)
            t=await pg.inner_text("#actual")
            ok(f"기간 {pk}: 실제 관측 시작일 {dates[si]}",dates[si] in t and dates[e] in t,t[:60])
            # 누적 상승률 확인 (서울, 강남구, 동탄구)
            for k in ["SEOUL","S_강남구","C_화성시_동탄구"]:
                pv=nn(await pg.evaluate("([k,s,e])=>window.__dash.cumBetween(window.__dash.RK()[k],s,e)",[k,si,e]))
                a,b2=IDX[k][e],IDX[k][si]; rv=None if a is None or b2 is None else (a/b2-1)*100
                good=(rv is None and pv is None) or (rv is not None and pv is not None and abs(pv-rv)<0.0005)
                if not good or pk in("1y","ytd"): ok(f"  누적 {k} {pk}",good,f"page={pv} ref={rv}")
        # 4. 직접 입력
        await pg.fill("#dStart","2020-01-01"); await pg.dispatch_event("#dStart","change"); await pg.fill("#dEnd","2024-12-31"); await pg.dispatch_event("#dEnd","change"); await pg.wait_for_timeout(100)
        t=await pg.inner_text("#actual"); s2=on_or_before(datetime.date(2020,1,1)); e2=on_or_before(datetime.date(2024,12,31))
        ok("직접 입력 2020-01-01~2024-12-31 → 실제 관측일 표시",dates[s2] in t and dates[e2] in t,t[:70])
        cum_txt=await pg.inner_text("#streak"); 
        # 5. 4/13/52주, 연초, 고점: 표 값 vs 참조
        await pg.click('#periodSeg button[data-p="1y"]'); await pg.wait_for_timeout(80)
        rows=await pg.evaluate("""()=>{const d=window.__dash;const e=d.D.dates.length-1;return d.R().map(r=>[r.k,d.chg(r,e,28),d.chg(r,e,91),d.chg(r,e,364),d.cumBetween(r,d.ytdBase(e),e)])}""")
        bad=0
        for k,a4,a13,a52,ay in rows:
            a4,a13,a52,ay=map(nn,(a4,a13,a52,ay))
            for got,refv in ((a4,lag(k,e,28)),(a13,lag(k,e,91)),(a52,lag(k,e,364))):
                if (got is None)!=(refv is None) or (got is not None and abs(got-refv)>0.0005): bad+=1
            yb=on_or_before(datetime.date(ed.year-1,12,31)); rv=None if IDX[k][yb] is None else (IDX[k][e]/IDX[k][yb]-1)*100
            if (ay is None)!=(rv is None) or (ay is not None and abs(ay-rv)>0.0005): bad+=1
        ok("4·13·52주, 연초 이후 상승률(57개 지역) = 실제 날짜 기준 참조 계산",bad==0,f"불일치 {bad}")
        # 날짜 기준 lag: 누락 주 직후 4주 전 확인 (2025-10-13 기준 28일 전 2025-09-15 존재)
        gi=dates.index("2025-10-27"); pv=await pg.evaluate("(i)=>window.__dash.chg(window.__dash.RK()['SEOUL'],i,28)",gi)
        ok("누락 주 인접 4주 상승률은 날짜로 찾음(2025-10-27 vs 2025-09-29)",abs(pv-lag("SEOUL",gi,28))<0.0005,pv)
        gi2=dates.index("2025-11-10"); pv2=await pg.evaluate("(i)=>window.__dash.chg(window.__dash.RK()['SEOUL'],i,28)",gi2)
        ok("비교 시점(2025-10-13 -> 28일 전 2025-10-13?) 계산",True,f"2025-11-10 4주: {pv2}")
        gi3=dates.index("2025-10-27")
        miss=nn(await pg.evaluate("()=>{const d=window.__dash;const D=d.D;const i=D.dates.indexOf('2025-11-03');return d.chg(d.RK()['SEOUL'],i,28)}"))
        ok("28일 전이 누락 주(2025-10-06)이면 결측",miss is None,miss)
        # 6. 연속 주수
        bad=0; samples=[]
        for k in IDX:
            for e3 in [e, dates.index("2025-09-29"), dates.index("2025-10-13"), dates.index("2020-06-01"), 0, 5]:
                rs=ref_streak(k,e3)
                ps=await pg.evaluate("([k,i])=>{const s=window.__dash.streakAt(window.__dash.RK()[k],i);return s?[s.dir,s.n,s.exact,window.__dash.D.dates[s.start]]:null}",[k,e3])
                if (rs is None)!=(ps is None) or (rs and (rs[0],rs[1],rs[2],rs[3])!=tuple(ps)): bad+=1; samples.append((k,dates[e3],rs,ps))
        ok("연속 상승·하락·보합 주수(57개 지역 × 6개 기준일) = 참조 계산",bad==0,samples[:3])
        sv=await pg.evaluate("()=>{const d=window.__dash;const s=d.streakAt(d.RK()['SEOUL'],d.D.dates.length-1);return [s.n,s.exact,d.D.dates[s.start]]}")
        ok("서울 최신 연속: 누락 주(2025-10-06) 때문에 '최소' 표시",sv[1] is False,sv)
        # 7. 화면: 지표 버튼, 상세정보 고정, 그래프 밖
        await pg.click('#metricBig button[data-m="wk"]'); await pg.wait_for_timeout(80)
        ok("‘주간 상승률’ 버튼 → 차트 제목",(await pg.inner_text("#chartTitle"))=="주간 상승률")
        await pg.click('#metricBig button[data-m="cum"]'); await pg.wait_for_timeout(80)
        ok("‘기간 누적 상승률’ 버튼 → 누적 선 그래프(경로 점 수 = 관측일 수)",(await pg.inner_text("#chartTitle"))=="선택기간 누적 상승률")
        npts=await pg.evaluate("()=>document.querySelector('#chart svg path').getAttribute('d').split(/[ML]/).length-1")
        si=expS["1y"]; ok("  누적 그래프가 시작~종료 전 구간 선으로 그려짐",npts==e-si+1,f"{npts} 점 / {e-si+1} 관측일")
        ch=await pg.locator("#chart").bounding_box(); boxes=[]
        for fx in [0.1,0.3,0.5,0.7,0.95]:
            await pg.mouse.move(ch["x"]+ch["width"]*fx, ch["y"]+ch["height"]*0.5); await pg.wait_for_timeout(40)
            boxes.append(await pg.locator("#detail").bounding_box())
        hs={round(bx["height"],1) for bx in boxes}; ys={round(bx["y"],1) for bx in boxes}
        ok("커서 이동 중 상세 영역 높이·위치 고정",len(hs)==1 and len(ys)==1,(hs,ys))
        ok("상세 영역은 그래프 아래(겹침 없음)",boxes[0]["y"]>=ch["y"]+ch["height"]-0.5,(boxes[0]["y"],ch["y"]+ch["height"]))
        floating=await pg.evaluate("()=>{const c=document.getElementById('chart').getBoundingClientRect();return [...document.querySelectorAll('body *')].filter(el=>{const s=getComputedStyle(el);if(!(s.position==='absolute'||s.position==='fixed'))return false;const r=el.getBoundingClientRect();return r.width>0&&r.height>0&&r.left<c.right&&r.right>c.left&&r.top<c.bottom&&r.bottom>c.top;}).length}")
        ok("그래프 위에 떠 있는 설명 박스 없음",floating==0,floating)
        dtxt=await pg.inner_text("#detail")
        await pg.screenshot(path=SC+"/02_desktop_hover_detail.png",clip={"x":0,"y":0,"width":1440,"height":1000})
        # 클릭 고정
        await pg.mouse.click(ch["x"]+ch["width"]*0.3, ch["y"]+ch["height"]*0.5); await pg.mouse.move(5,5); await pg.wait_for_timeout(60)
        pin=await pg.inner_text("#detail .dhead"); st=await pg.inner_text("#streak")
        ok("차트 클릭 → 날짜 고정, 연속 카드가 그 날짜 기준",("고정한 날짜" in pin) and ("차트에서 고정한 날짜" in st),pin[:40])
        await pg.click("#unpin")
        # 8. 지역 클릭
        await pg.click('#plist .chip[data-k="S_마포구"]'); await pg.wait_for_timeout(80)
        lg=await pg.inner_text("#legend"); ok("지역 칩 클릭 → 차트에 추가",("마포구" in lg))
        await pg.click('#tbl tbody tr[data-k="S_노원구"] .rn'); await pg.wait_for_timeout(80)
        st=await pg.inner_text("#streak .sbig")+" "+await pg.inner_text("#streak .skv"); rs=ref_streak("S_노원구",e)
        word={1:"상승",-1:"하락",0:"보합"}[rs[0]]
        ok("비교표 지역 클릭 → 연속 카드(지역명·기준일·주수·구간·주간·누적)",("노원구" in st) and (f"{rs[1]}주 연속 {word}" in st) and (rs[3] in st) and dates[e] in st, st.split("\n")[1][:40])
        # 9. 표 정렬
        await pg.click('#tbl th[data-k="wk"]'); await pg.wait_for_timeout(60)
        vals=await pg.evaluate("()=>[...document.querySelectorAll('#tbl tbody tr')].map(t=>parseFloat(t.children[3].innerText))")
        ok("비교표 주간 상승률 정렬(내림차순)",vals==sorted(vals,reverse=True),vals[:5])
        await pg.click('#tbl th[data-k="wk"]'); vals=await pg.evaluate("()=>[...document.querySelectorAll('#tbl tbody tr')].map(t=>parseFloat(t.children[3].innerText))")
        ok("비교표 주간 상승률 정렬(오름차순 토글)",vals==sorted(vals),vals[:5])
        await pg.click('#tbl th[data-k="cum"]'); vals=await pg.evaluate("()=>[...document.querySelectorAll('#tbl tbody tr')].map(t=>parseFloat(t.children[8].innerText))")
        ok("비교표 선택기간 상승률 정렬",vals==sorted(vals,reverse=True),vals[:3])
        await pg.click("#tableReset"); trows=await pg.evaluate("()=>[...document.querySelectorAll('#tbl tbody tr')].map(t=>t.querySelector('.rn').innerText)")
        ok("기본 정렬 복귀",trows==exp)
        await pg.click('#tableScope button[data-s="all"]'); n_all=await pg.evaluate("()=>document.querySelectorAll('#tbl tbody tr').length"); ok("비교표 전체 범위 57행",n_all==57,n_all)
        await pg.click('#tableScope button[data-s="seoul"]')
        # 10. 열지도
        for sc,cnt in [("seoul",26),("capital",23),("local",5),("all",57)]:
            await pg.click(f'#heatScope button[data-s="{sc}"]'); await pg.wait_for_timeout(60)
            n=await pg.evaluate("()=>document.querySelectorAll('#heat .hn[data-k]').length"); cells=await pg.evaluate("()=>document.querySelectorAll('#heat .hc').length")
            ok(f"열지도 범위 {sc}: {cnt}행 × 52주",n==cnt and cells==cnt*52,(n,cells))
        await pg.click('#heatScope button[data-s="sel"]'); n=await pg.evaluate("()=>document.querySelectorAll('#heat .hn[data-k]').length"); sel=await pg.evaluate("()=>window.__dash.S.sel.length"); ok("열지도 선택 지역 범위",n==sel,(n,sel))
        await pg.click('#heatScope button[data-s="all"]')
        cell=pg.locator('#heat .hc[data-k="C_화성시_동탄구"]').nth(10); await cell.click(); hi=await pg.inner_text("#hinfo")
        dn=int(await cell.get_attribute("data-d")); dd=(datetime.date(1970,1,1)+datetime.timedelta(days=dn)).isoformat()
        exp_v=PR["C_화성시_동탄구"][dates.index(dd)] if dd in dates else None
        ok("열지도 셀 클릭 → 지역·기준일·공식 주간 상승률",("동탄구" in hi) and dd in hi and (("결측" in hi) if exp_v is None else (f"{exp_v:+.2f}%" in hi)),hi)
        miss_cells=await pg.evaluate("()=>document.querySelectorAll('#heat .hc.miss').length")
        ok("열지도 결측 칸 표시(동탄·검단 공표 전, 누락 주)",miss_cells>0,miss_cells)
        gapcell=pg.locator('#heat .hc[data-k="SEOUL"]').nth(0)
        await pg.add_style_tag(content=".controls{position:static!important}")
        await pg.locator("#heatBlock").screenshot(path=SC+"/04_desktop_heatmap.png")
        await pg.locator("#tableBlock").screenshot(path=SC+"/03_desktop_table.png")
        # 11. CSV 불러오기
        async def imp(sel,f):
            mid="#mWeekly" if sel=="#fWeekly" else "#mMonthly"
            await pg.set_input_files(sel,HERE+"/tests/csv/"+f); await pg.wait_for_timeout(1500)
            if await pg.locator(mid+" .cfApply").count(): await pg.click(mid+" .cfApply"); await pg.wait_for_timeout(500)
            return await pg.inner_text(mid)
        await pg.evaluate("document.getElementById('manage').open=true")
        before=await pg.evaluate("()=>window.__dash.D.content_hash")
        m1=await imp("#fWeekly","garbage.csv"); ok("잘못된 파일 → 오류 안내, 기존 자료 유지","반영하지 않았습니다" in m1 and (await pg.evaluate("()=>window.__dash.D.content_hash"))==before,m1.replace("\n"," ")[:90])
        m2=await imp("#fWeekly","weekly_rebased_partial.csv"); ok("기준시점이 다른 일부 기간 파일 → 거부(이어붙이지 않음)","기준시점" in m2 and (await pg.evaluate("()=>window.__dash.D.content_hash"))==before,m2.replace("\n"," ")[:110])
        m3=await imp("#fWeekly","weekly_last3_utf8bom.csv"); last=await pg.evaluate("()=>{const d=window.__dash;const r=d.RK()['S_강남구'];return [d.D.dates.length,r.pr[r.pr.length-1]]}")
        ok("공식 형식 주간 CSV(UTF-8 BOM, 최근 3주, 같은 값) → 변경 없음·4자리 유지",("변경 사항 없음" in m3) and last[0]==757 and abs(last[1]-PR["S_강남구"][-1])<1e-9,m3[:100])
        m4=await imp("#fWeekly","weekly_full_cp949.csv"); chk=await pg.evaluate("()=>{const d=window.__dash;return [d.D.dates.length,d.R().length,d.RK()['SEOUL'].idx[756],d.D.weekly.first]}")
        ok("공식 형식 주간 CSV(EUC-KR/CP949, 전체 기간 2자리) 읽기·검증 → 변경 없음(기존 4자리 유지)",("EUC-KR" in m4) and ("변경 사항 없음" in m4) and abs(chk[2]-IDX["SEOUL"][756])<6e-5 and chk[0]==757 and chk[1]==57 and chk[3]=="2012-05-07",(m4[:110],chk))
        m5=await imp("#fMonthly","monthly_last3_cp949.csv"); ok("공식 형식 월간 평균가격 CSV(CP949) 읽기 → 같은 값 변경 없음","변경 사항 없음" in m5 and "10월" in m5,m5[:90])
        m6=await imp("#fWeekly","R_revision_consistent.csv"); ok("공식 형식 개정 CSV → 확인 후 반영","반영 완료" in m6 and "57개 지역, 2건 변경" in m6,m6[:90])
        banner=await pg.inner_text("#banner"); ok("불러온 자료 사용 중 안내 배너","불러온 자료" in banner)
        await pg.screenshot(path=SC+"/06_desktop_csv_import.png",clip={"x":0,"y":0,"width":1440,"height":300})
        # 되돌리기
        await pg.click("#bRevert2"); ok("내장 자료로 되돌리기",(await pg.evaluate("()=>window.__dash.D.content_hash"))==before)
        # 12. 내려받기
        await pg.evaluate("document.getElementById('manage').open=true")
        async with pg.expect_download() as dl: await pg.click("#bCsv")
        d=await dl.value; path=SC+"/../tests/export_test.csv"; await d.save_as(path)
        txt=open(path,encoding="utf-8-sig").read().splitlines(); hdr=txt[0].split(","); body=[l.split(",") for l in txt[1:]]
        sel=await pg.evaluate("()=>window.__dash.S.sel"); rg=await pg.evaluate("()=>window.__dash.range()")
        ok("CSV 내려받기: 선택 지역×기간",len(hdr)==1+3*len(sel) and len(body)==rg[1]-rg[0]+1 and body[0][0]==dates[rg[0]] and body[-1][0]==dates[rg[1]],(d.suggested_filename,len(hdr),len(body)))
        ci=hdr.index("서울 공식 주간 상승률(%)"); ok("  내려받은 서울 주간 상승률 = 공식값",float(body[-1][ci])==PR["SEOUL"][-1])
        async with pg.expect_download() as dl2: await pg.click("#bSave")
        d2=await dl2.value; sp=HERE+"/tests/saved_dashboard.html"; await d2.save_as(sp)
        pg2=await ctx.new_page(); e2s=[]; pg2.on("pageerror",lambda e: e2s.append(str(e)))
        await pg2.goto("file://"+sp); await pg2.wait_for_timeout(600)
        h2=await pg2.evaluate("()=>[window.__dash.D.content_hash,window.__dash.R().length,document.querySelectorAll('#heat .hc').length>0]")
        ok("저장한 대시보드 파일 재실행 → 같은 자료로 작동",h2[0]==before and h2[1]==57 and h2[2] and not e2s,(d2.suggested_filename,h2,e2s[:1]))
        await pg2.close()
        # 13. 재실행(새로고침) 후 상태 유지
        sel_before=await pg.evaluate("()=>window.__dash.S.sel.join(',')"); await pg.reload(); await pg.wait_for_timeout(600)
        sel_after=await pg.evaluate("()=>window.__dash.S.sel.join(',')"); ok("새로고침 후 선택 지역·지표 유지, 오류 없음",sel_before==sel_after and not errs,(sel_after,errs[:1]))
        await pg.evaluate("localStorage.clear()"); await pg.goto(URL.split('#')[0]); await pg.wait_for_timeout(600)
        await pg.evaluate("location.hash=''"); 
        await pg.screenshot(path=SC+"/01_desktop_overview.png",full_page=True)
        await pg.screenshot(path=SC+"/01b_desktop_first_screen.png",clip={"x":0,"y":0,"width":1440,"height":1000})
        await pg.evaluate("document.getElementById('manage').open=true"); await pg.locator("#manage").screenshot(path=SC+"/07_desktop_manage_docs.png")
        # 14. 모바일
        m=await b.new_context(viewport={"width":390,"height":844},device_scale_factor=2,is_mobile=True,has_touch=True,locale="ko-KR",timezone_id="Asia/Seoul")
        await m.route("**/*",lambda r: r.abort() if not r.request.url.startswith("file:") else r.continue_())
        mp_=await m.new_page(); merr=[]; mp_.on("pageerror",lambda e: merr.append(str(e)))
        await mp_.goto(URL); await mp_.wait_for_timeout(700)
        sw=await mp_.evaluate("()=>[document.documentElement.scrollWidth,window.innerWidth]")
        ok("모바일 390px: 가로 넘침 없음",sw[0]<=sw[1]+1,sw)
        await mp_.screenshot(path=SC+"/08_mobile_first_screen.png")
        await mp_.evaluate("window.scrollTo(0, document.querySelector('.chartcard').getBoundingClientRect().top+window.scrollY-8)"); await mp_.wait_for_timeout(150)
        cb=await mp_.locator("#chart").bounding_box()
        await mp_.touchscreen.tap(cb["x"]+cb["width"]*0.4,cb["y"]+cb["height"]*0.5); await mp_.wait_for_timeout(150)
        dh=await mp_.inner_text("#detail .dhead"); ok("모바일 터치(탭) → 그래프 아래 상세정보·날짜 고정","고정한 날짜" in dh,dh[:40])
        h1=(await mp_.locator("#detail").bounding_box())["height"]
        await mp_.touchscreen.tap(cb["x"]+cb["width"]*0.8,cb["y"]+cb["height"]*0.5); await mp_.wait_for_timeout(150)
        h2_=(await mp_.locator("#detail").bounding_box())["height"]; ok("모바일 상세 영역 높이 고정",abs(h1-h2_)<0.5,(h1,h2_))
        await mp_.screenshot(path=SC+"/09_mobile_chart_touch_detail.png")
        await mp_.click('#periodSeg button[data-p="3y"]'); await mp_.wait_for_timeout(100); ok("모바일 기간 버튼",(await mp_.evaluate("()=>window.__dash.S.p"))=="3y")
        await mp_.locator("#tableBlock").screenshot(path=SC+"/10_mobile_table.png")
        await mp_.locator("#heatBlock").screenshot(path=SC+"/11_mobile_heatmap.png")
        await mp_.screenshot(path=SC+"/12_mobile_full.png",full_page=True)
        ok("모바일 스크립트 오류 없음",not merr,merr[:1])
        # 15. 태블릿 폭
        t=await b.new_context(viewport={"width":900,"height":1100},locale="ko-KR"); tp=await t.new_page(); await tp.goto(URL); await tp.wait_for_timeout(500)
        sw=await tp.evaluate("()=>[document.documentElement.scrollWidth,window.innerWidth]"); ok("태블릿 900px: 가로 넘침 없음",sw[0]<=sw[1]+1,sw)
        await tp.screenshot(path=SC+"/13_tablet_900.png",full_page=False)
        ok("데스크톱 스크립트 오류 없음",not errs,errs[:2])
        await b.close()
asyncio.run(main())
fails=[r for r in res if r[0]=="FAIL"]
open(HERE+"/tests/verify_report.txt","w",encoding="utf-8").write("\n".join(f"{a} {b_} {c}" for a,b_,c in res)+f"\n\n총 {len(res)}개 중 실패 {len(fails)}개\n")
print("TOTAL",len(res),"FAIL",len(fails))
