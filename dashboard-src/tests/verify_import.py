import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import pwlaunch as _pwl
"""P0/P1/P2 2차 수정 검증: CSV 전부-아니면-전무, 확인 단계, 정밀도·새로고침 유지, 리뷰어 CSV, † 표시, 시작일 자료 없음 배지, 날짜 경고, 팔레트, 모바일."""
import asyncio, json, glob, os, colorsys, datetime
from playwright.async_api import async_playwright
HERE="/workspace/seoul-dashboard"; URL="file://"+HERE+"/Seoul_Apartment_Dashboard.html"; URL=_os.environ.get("DASH_URL", URL); SC=HERE+"/screens"
REV=HERE+"/tests/csv_review"   # 검토자(그록) CSV 사례. 저장소에는 tests/fixtures_csv.tgz.b64(cp949 등 비 UTF-8 포함)로 보관
if not _os.path.isdir(REV) or not _os.path.isdir(HERE+"/tests/csv"):
    import subprocess as _sp; _sp.run(f"base64 -d {HERE}/tests/fixtures_csv.tgz.b64 | tar xz -C {HERE}/tests", shell=True, check=True)
res=[]
def ok(n,c,d=""):
    res.append(("PASS" if c else "FAIL",n,d)); print(("PASS " if c else "FAIL ")+n+(" — "+str(d) if d else ""))
PROBE='''()=>{const d=window.__dash; const r=d.RK(); const g=r['S_강남구']; const n=d.D.dates.length;
 return {hash:d.D.content_hash,n:n,last:d.D.dates[n-1],gang:[g.idx[n-1],g.pr[n-1]],src:document.getElementById('storeInfo').textContent,price:g.price,pm:d.D.monthly.month}}'''
async def newctx(b,**kw):
    ctx=await b.new_context(viewport=kw.get("vp",{"width":1440,"height":1000}),locale="ko-KR",timezone_id="Asia/Seoul",accept_downloads=True,**({"is_mobile":True,"has_touch":True,"device_scale_factor":2} if kw.get("mob") else {}))
    await ctx.route("**/*",lambda r: r.abort() if not r.request.url.startswith(("file:","data:")) else r.continue_())
    pg=await ctx.new_page(); errs=[]
    pg.on("pageerror",lambda e: errs.append(str(e))); pg.on("console",lambda m: errs.append(m.text) if m.type=="error" else None)
    if kw.get("now"): await pg.clock.install(time=kw["now"])
    await pg.goto(URL); await pg.wait_for_timeout(500)
    await pg.evaluate("document.getElementById('manage').open=true")
    return ctx,pg,errs
async def upload(pg,sel,path,apply=True):
    msgid="#mWeekly" if sel=="#fWeekly" else "#mMonthly"
    await pg.set_input_files(sel,path); await pg.wait_for_timeout(900)
    msg=await pg.inner_text(msgid); confirm=await pg.locator(msgid+" .cfApply").count()>0
    if confirm and apply: await pg.click(msgid+" .cfApply"); await pg.wait_for_timeout(500); msg2=await pg.inner_text(msgid)
    else: msg2=msg
    return msg.replace("\n"," "),confirm,msg2.replace("\n"," ")
async def main():
    async with async_playwright() as p:
        b=await _pwl.launch(p)
        ctx,pg,errs=await newctx(b)
        base=await pg.evaluate(PROBE)
        ok("내장 자료 강남 2026-11-23 지수 소수 넷째 자리",abs(base["gang"][0]-95.4908)<1e-9,base["gang"])
        # 1) 리뷰어 CSV 전부
        exp_reject=["A_absurd","A_binary","A_dupdates","A_empty","A_fewregions","A_header_only","A_html","A_textvals","A_truncated","A_unknownregion","B_cp949_revision","B_cp949_last3_newweek"]
        # B_cp949_last3_newweek는 2026-11-30 주를 담은 파일: 그 날짜가 '미래'일 때만 거부가 정답(2026-11-29 작성). 지난 뒤에는 정상 수용이 정답.
        import datetime as _dt
        _FUTURE = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=9))).date() < _dt.date(2026,11,30)
        if not _FUTURE: exp_reject.remove("B_cp949_last3_newweek")
        for f in sorted(glob.glob(REV+"/*.csv")):
            name=os.path.basename(f)[:-4]
            await pg.evaluate("localStorage.removeItem('seoulAptDash.data.v1')"); await pg.reload(); await pg.wait_for_timeout(400); await pg.evaluate("document.getElementById('manage').open=true")
            before=await pg.evaluate(PROBE)
            msg,conf,_=await upload(pg,"#fWeekly",f,apply=False)
            after=await pg.evaluate(PROBE)
            if name=="B_cp949_last3_newweek" and not _FUTURE:
                ok(f"리뷰어 {name}: 지난 주(2026-11-30) 새 기준일 → 확인 단계 표시, 확정 전 자료 불변","새 기준일 1개" in msg and bool(conf) and after["hash"]==before["hash"],msg[:150])
            elif name in exp_reject:
                ok(f"리뷰어 {name}: 거부·기존 자료 유지","반영하지 않았습니다" in msg and not conf and after["hash"]==before["hash"],msg[:150])
            else:
                ok(f"리뷰어 {name}: 기존과 같은 값 → 변경 없음(정밀도 유지)",("변경 사항 없음" in msg) and after["hash"]==before["hash"] and abs(after["gang"][0]-95.4908)<1e-9,msg[:150])
            if name in ("A_truncated","A_textvals","A_fewregions","A_absurd","B_cp949_revision") or (name=="B_cp949_last3_newweek" and _FUTURE):
                await pg.locator(".mgrid").screenshot(path=f"{SC}/20_csv_{name}.png")
        m=dict()
        for name,key in [("A_truncated","잘려"),("A_textvals","숫자가 아닌 값"),("A_fewregions","지역이 부족"),("A_unknownregion","노원구"),("A_dupdates","두 번"),("A_absurd","범위 밖"),] + ([("B_cp949_last3_newweek","아직 오지 않은 기준일")] if _FUTURE else []) + [("B_cp949_revision","증감률")]:
            await pg.reload(); await pg.wait_for_timeout(300); await pg.evaluate("document.getElementById('manage').open=true")
            msg,_,_=await upload(pg,"#fWeekly",f"{REV}/{name}.csv",apply=False); ok(f"  {name} 거부 사유 안내('{key}')",key in msg,msg[:120])
        # 2) 확인 단계 + 수정 반영 + 새로고침 유지
        await pg.reload(); await pg.wait_for_timeout(300); await pg.evaluate("document.getElementById('manage').open=true")
        msg,conf,_=await upload(pg,"#fWeekly",HERE+"/tests/csv/R_revision_consistent.csv",apply=False)
        ok("일관된 개정 파일 → 반영 전 확인 단계 'N개 지역, M건 변경'",conf and "57개 지역, 2건 변경" in msg,msg[:140])
        await pg.locator(".mgrid").screenshot(path=f"{SC}/21_csv_confirm.png")
        await pg.click("#mWeekly .cfCancel"); h=await pg.evaluate(PROBE); ok("  취소 → 기존 자료 그대로",h["hash"]==base["hash"])
        msg,conf,msg2=await upload(pg,"#fWeekly",HERE+"/tests/csv/R_revision_consistent.csv")
        a=await pg.evaluate(PROBE); ok("  반영 → 강남 11-23 지수 95.40 / -0.44%",abs(a["gang"][0]-95.40)<1e-9 and abs(a["gang"][1]+0.44)<1e-9 and "반영 완료" in msg2,(a["gang"],msg2[:80]))
        other=await pg.evaluate("()=>window.__dash.RK()['S_서초구'].idx[window.__dash.D.dates.length-1]")
        ok("  다른 지역은 4자리 정밀도 유지(서초 반올림 일치 값 덮어쓰지 않음)",round(other,4)!=round(other,2),other)
        await pg.reload(); await pg.wait_for_timeout(500); r=await pg.evaluate(PROBE)
        ok("  같은 마지막 주라도 새로고침 후 불러온 자료 유지",r["hash"]==a["hash"] and abs(r["gang"][0]-95.40)<1e-9 and "불러온" in r["src"],r)
        ban=await pg.inner_text("#banner"); ok("  사용 중 배너 표시","직접 불러온 자료" in ban,ban[:60])
        await pg.click("#bRevert2"); await pg.wait_for_timeout(200); ok("  내장 자료로 되돌리기",(await pg.evaluate(PROBE))["hash"]==base["hash"])
        # 다른 내장 자료 위에서 만든 오래된 저장 자료 → 사용 안 함 + 안내
        await pg.evaluate("""()=>{const d=JSON.parse(document.getElementById('dashboard-data').textContent); d.content_hash='old'; localStorage.setItem('seoulAptDash.data.v1',JSON.stringify({v:2,based_on:'other',data:d}));}""")
        await pg.reload(); await pg.wait_for_timeout(400); ban=await pg.inner_text("#banner"); h=await pg.evaluate(PROBE)
        ok("다른 내장 자료 기반의 같은/오래된 저장 자료 → 사용하지 않고 안내",h["hash"]==base["hash"] and "사용하지 않았습니다" in ban,ban[:80])
        # 3) 월간
        await pg.evaluate("localStorage.removeItem('seoulAptDash.data.v1')"); await pg.reload(); await pg.wait_for_timeout(300); await pg.evaluate("document.getElementById('manage').open=true")
        for f,key in [("M_textval.csv","숫자가 아닌 값"),("M_few.csv","지역이 부족")]:
            msg,conf,_=await upload(pg,"#fMonthly",HERE+"/tests/csv/"+f,apply=False); ok(f"월간 {f} 거부('{key}')","반영하지 않았습니다" in msg and key in msg and not conf,msg[:110])
        msg,conf,_=await upload(pg,"#fMonthly",HERE+"/tests/csv/monthly_last3_cp949.csv",apply=False); ok("월간 같은 자료 → 변경 없음","변경 사항 없음" in msg,msg[:90])
        msg,conf,msg2=await upload(pg,"#fMonthly",HERE+"/tests/csv/M_newmonth.csv"); a=await pg.evaluate(PROBE)
        ok("월간 새 기준월 → 확인('57개 지역, N건 변경') 후 반영",conf and "건 변경" in msg and a["pm"]=="202611" and "반영 완료" in msg2,(msg[:80],a["pm"]))
        await pg.evaluate("localStorage.removeItem('seoulAptDash.data.v1')")
        await ctx.close()
        # 4) 새 주 파일(시계를 2026-12-04로) → 확인 후 반영, 새 주는 2자리, 기존 주 4자리 유지
        ctx,pg,errs2=await newctx(b,now=datetime.datetime(2026,12,4,10,0,tzinfo=datetime.timezone(datetime.timedelta(hours=9))))
        msg,conf,msg2=await upload(pg,"#fWeekly",HERE+"/tests/csv/R_newweek.csv")
        a=await pg.evaluate("()=>{const d=window.__dash;const g=d.RK()['S_강남구'];const n=d.D.dates.length;return [n,d.D.dates[n-1],g.idx[n-2],g.idx[n-1]]}")
        ok("새 기준일 1주 추가 파일(12-04 시점) → 확인 후 반영, 기존 11-23 값 4자리 유지",conf and a[0]==758 and a[1]=="2026-11-30" and abs(a[2]-95.4908)<1e-9,(msg[:120],a))
        await pg.evaluate("localStorage.clear()"); await ctx.close()
        # 5) 화면 기능
        ctx,pg,errs3=await newctx(b)
        await pg.evaluate("localStorage.clear()"); await pg.reload(); await pg.wait_for_timeout(400)
        cols=await pg.evaluate("()=>[...new Set([...document.querySelectorAll('#chart path')].map(p=>p.getAttribute('stroke')))]")
        def hue_red(hx):
            r,g,b_=[int(hx[i:i+2],16)/255 for i in (1,3,5)]; h,l,s=colorsys.rgb_to_hls(r,g,b_); return s>0.35 and (h<0.06 or h>0.94)
        ok("선 색에 빨강 계열 없음(상승=빨강과 구분)",not any(hue_red(c) for c in cols if c and c.startswith('#')),cols)
        await pg.click('#plist .chip[data-k="C_화성시_동탄구"]'); await pg.click('#plist .chip[data-k="I_검단구"]') if await pg.locator('#plist .chip[data-k="I_검단구"]').count() else None
        await pg.click('#periodSeg button[data-p="1y"]'); await pg.click('#metricBig button[data-m="cum"]'); await pg.wait_for_timeout(150)
        lg=await pg.inner_text("#legend"); dash=await pg.evaluate("()=>[...document.querySelectorAll('#chart path[stroke-dasharray]')].length")
        ok("1년 누적: 동탄구 '시작일 자료 없음' 배지 + 점선(첫 관측 기준)","시작일 자료 없음" in lg and dash>=1,(lg.replace("\n"," ")[:160],dash))
        note=await pg.inner_text("#chartNote"); ok("  차트 아래 설명(첫 관측일 명시)","첫 관측일 기준" in note and "동탄구" in note,note[:120])
        dt=await pg.inner_text("#detail"); ok("  상세 영역 값에 * 표시","*" in dt)
        await pg.locator(".chartcard").screenshot(path=SC+"/22_desktop_dongtan_1y_cum.png")
        # † 표시
        await pg.fill("#dStart","2025-06-01"); await pg.dispatch_event("#dStart","change"); await pg.fill("#dEnd","2025-12-31"); await pg.dispatch_event("#dEnd","change"); await pg.wait_for_timeout(150)
        await pg.click('#metricBig button[data-m="wk"]'); await pg.wait_for_timeout(100)
        gm=await pg.evaluate("()=>document.querySelectorAll('#chart .gapmk').length"); hd=await pg.evaluate("()=>[document.querySelectorAll('#heat .hx.hdag').length,document.querySelectorAll('#heat .hc.dag').length]")
        note=await pg.inner_text("#chartNote")
        ok("† 누락 주 직후 표시: 차트 마커·설명, 열지도 머리·셀",gm==1 and hd[0]>=1 and hd[1]>0 and "2025-10-13" in note,(gm,hd,note[:90]))
        await pg.locator(".chartcard").screenshot(path=SC+"/23_desktop_dagger_chart.png"); await pg.locator("#heatBlock").screenshot(path=SC+"/24_desktop_dagger_heat.png")
        # 주간 지표일 때 상세 중복 열 없음
        dh=await pg.inner_text("#detail .dcols"); ok("주간 지표: 상세 머리에 '선택 지표'·'공식 주간' 중복 없음","선택 지표" not in dh and dh.count("공식 주간")==2,dh.replace("\n"," ")[:80])
        # 날짜 경고
        p0=await pg.evaluate("()=>[window.__dash.S.cs,window.__dash.S.ce]")
        await pg.fill("#dStart","2026-05-01"); await pg.dispatch_event("#dStart","change"); await pg.fill("#dEnd","2026-01-01"); await pg.dispatch_event("#dEnd","change"); await pg.wait_for_timeout(100)
        dm=await pg.inner_text("#dateMsg"); p1=await pg.evaluate("()=>[window.__dash.S.cs,window.__dash.S.ce]")
        ok("직접 입력 시작>종료 → 경고, 기간 바꾸지 않음(자동 교환 없음)","늦습니다" in dm and p1==p0,(dm[:60],p0,p1))
        await pg.evaluate("()=>{const a=document.getElementById('dStart'),b=document.getElementById('dEnd'); a.value='2026-01-05'; b.value='2027-03-01'; b.dispatchEvent(new Event('change'));}"); await pg.wait_for_timeout(100)
        dm=await pg.inner_text("#dateMsg"); act=await pg.inner_text("#actual")
        ok("미래 종료일 → 최신 기준일까지 표시 안내","아직 없어" in dm and "2026-11-23" in act,dm[:80])
        await pg.locator("#controls").screenshot(path=SC+"/25_desktop_date_warning.png")
        await pg.click('#periodSeg button[data-p="1y"]'); await pg.click('#metricBig button[data-m="cum"]')
        # 최소 59주 설명
        await pg.select_option("#focusSel","SEOUL"); await pg.wait_for_timeout(100)
        why=await pg.inner_text("#streak"); tw=await pg.inner_text("#tableWhy"); kp=await pg.inner_text("#kpis")
        ok("'최소 59주' 이유(2025-10-06 미공표) 인라인 표시: 연속 카드·비교표·KPI",all("2025-10-06" in x for x in (why,tw,kp)),[("2025-10-06" in x) for x in (why,tw,kp)]+[kp[:120]])
        # 억 표시
        t1=await pg.inner_text('#tbl tbody tr[data-k="S_서초구"] td:nth-child(2)'); ok("평균가격 천원과 억 함께(2,731,721 · 27.3억)","2,731,721" in t1 and "27.3억" in t1,t1)
        # 빈 공간: 차트 카드 아래 ~ 표 사이 간격
        gap=await pg.evaluate("()=>{const a=document.querySelector('.main').getBoundingClientRect(), c=document.querySelector('.chartcard').getBoundingClientRect(), s=document.querySelector('.side').getBoundingClientRect(); return [Math.round(a.bottom-c.bottom),Math.round(Math.abs(s.bottom-c.bottom))]}")
        ok("데스크톱 차트 카드 아래 빈 공간 없음(옆 열과 높이 맞춤)",gap[0]<=4 and gap[1]<=24,gap)
        # CSV 내보내기 첫 줄 = 열 제목, 설명 TXT 별도
        await pg.evaluate("document.getElementById('manage').open=true")
        async with pg.expect_download() as dl: await pg.click("#bCsv")
        d=await dl.value; pth=HERE+"/tests/export_test.csv"; await d.save_as(pth); first=open(pth,encoding="utf-8-sig").readline()
        ok("내보낸 CSV 첫 줄이 #주석이 아닌 열 제목",first.startswith("날짜,"),first[:50])
        async with pg.expect_download() as dl: await pg.click("#bMeta")
        d=await dl.value; ok("출처·정의는 별도 TXT로 내려받기",d.suggested_filename.endswith("_설명.txt"),d.suggested_filename)
        fe=await pg.evaluate("()=>[...document.styleSheets].some(s=>{try{return [...s.cssRules].some(r=>r.cssText.includes('@font-face')&&r.cssText.includes('data:font/woff2'))}catch(e){return false}})")
        ok("Pretendard 글꼴 파일 내장, 외부 글꼴 링크 없음",fe and not await pg.evaluate("()=>!!document.querySelector('link[href*=\"cdn\"]')") and await pg.evaluate("()=>document.fonts.check('16px \"Pretendard Variable\"')"))
        ok("오프라인(외부 차단) 콘솔·스크립트 오류 없음",not (errs3),errs3[:2])
        await pg.screenshot(path=SC+"/01_desktop_overview.png",full_page=True)
        await ctx.close()
        # 6) 모바일 390
        ctx,mp,merr=await newctx(b,vp={"width":390,"height":844},mob=True)
        await mp.evaluate("localStorage.clear()"); await mp.reload(); await mp.wait_for_timeout(500)
        cb=await mp.locator("#chart").bounding_box(); ok("모바일 첫 화면(390×844)에 차트 전체가 보임",cb["y"]>0 and cb["y"]+cb["height"]<=844,cb)
        await mp.screenshot(path=SC+"/08_mobile_first_screen.png")
        await mp.click("#optToggle"); await mp.wait_for_timeout(100); vis=await mp.is_visible("#metricSeg"); await mp.screenshot(path=SC+"/08b_mobile_options_open.png"); await mp.click("#optToggle")
        ok("모바일 옵션 펼치기(4·13·52주·날짜 입력)",vis)
        tbl=await mp.evaluate("()=>{const w=document.querySelector('#tableBlock .twrap');const ths=[...document.querySelectorAll('#tbl thead th')].filter(t=>getComputedStyle(t).display!=='none');return [ths.length,w.scrollWidth<=w.clientWidth+1,ths.map(t=>t.innerText.split('\\n')[0])]}")
        ok("모바일 비교표: 핵심 5열이 가로 스크롤 없이 보임",tbl[0]==5 and tbl[1],tbl)
        stc=await mp.inner_text('#tbl tbody tr[data-k="S_서초구"] td:nth-child(3)'); ok("  연속 표기 ‘↓16주’",stc.strip()=="↓16주",stc)
        await mp.locator("#tableBlock").screenshot(path=SC+"/10_mobile_table.png")
        await mp.click("#tableMore"); await mp.wait_for_timeout(100); n2=await mp.evaluate("()=>[...document.querySelectorAll('#tbl thead th')].filter(t=>getComputedStyle(t).display!=='none').length")
        ok("  ‘모든 열 보기’로 11열 펼침",n2==11,n2); await mp.locator("#tableBlock").screenshot(path=SC+"/10b_mobile_table_all.png"); await mp.click("#tableMore")
        hc=await mp.evaluate("()=>{const c=document.querySelector('#heat .hc').getBoundingClientRect();return [c.width,c.height,document.querySelectorAll('#heat .hx').length-1]}")
        ok("모바일 열지도: 26주, 칸 너비 8px 이상",hc[2]==26 and hc[0]>=8,hc)
        await mp.locator("#heatBlock").screenshot(path=SC+"/11_mobile_heatmap.png")
        await mp.evaluate("window.scrollTo(0, document.querySelector('.chartcard').getBoundingClientRect().top+window.scrollY-8)"); await mp.wait_for_timeout(150)
        cb=await mp.locator("#chart").bounding_box(); await mp.touchscreen.tap(cb["x"]+cb["width"]*0.45,cb["y"]+cb["height"]*0.5); await mp.wait_for_timeout(200)
        ub=await mp.evaluate("()=>{const u=document.getElementById('unpin'),h=document.querySelector('#detail .dhead');if(!u)return null;const a=u.getBoundingClientRect(),b=h.getBoundingClientRect();return [a.right<=b.right+0.5,u.scrollWidth<=u.clientWidth+1,u.innerText]}")
        sth=await mp.evaluate("()=>{const s=[...document.querySelectorAll('#detail .dcols .st')][0];return [s.innerText,s.scrollWidth<=s.clientWidth+1]}")
        ok("모바일 '고정 해제' 버튼·'연속' 머리 잘림 없음",ub and ub[0] and ub[1] and sth[1],(ub,sth))
        await mp.locator(".chartcard").screenshot(path=SC+"/09_mobile_chart_touch_detail.png")
        sw=await mp.evaluate("()=>[document.documentElement.scrollWidth,innerWidth]"); ok("모바일 가로 넘침 없음",sw[0]<=sw[1]+1,sw)
        await mp.screenshot(path=SC+"/12_mobile_full.png",full_page=True)
        ok("모바일 오류 없음",not merr,merr[:2])
        await ctx.close(); await b.close()
asyncio.run(main())
fails=[r for r in res if r[0]=="FAIL"]
open(HERE+"/tests/verify_import_report.txt","w",encoding="utf-8").write("\n".join(f"{a} {b_} {c}" for a,b_,c in res)+f"\n\n총 {len(res)}개 중 실패 {len(fails)}개\n")
print("TOTAL",len(res),"FAIL",len(fails))
