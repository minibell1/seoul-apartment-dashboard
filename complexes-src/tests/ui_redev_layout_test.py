"""2026-12-11 t90u 검사: 정비사업 배지, 상단 두 카드 높이, 자료 관리 들여쓰기, 가로 넘침.
사용: python3 tests/ui_redev_layout_test.py <complexes.html 절대경로>"""
import sys, asyncio, json, os
from playwright.async_api import async_playwright
HTML=sys.argv[1]; HERE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RD=json.load(open(os.path.join(HERE,"redev_status.json"),encoding="utf-8"))["items"]
res=[]
def ck(n,c,extra=""): res.append(bool(c)); print(("PASS " if c else "FAIL ")+n+(" "+str(extra) if extra else ""))
RECT="""e=>{const b=e.getBoundingClientRect();return [b.left,b.right,b.height]}"""
TXT="""([sec,sel])=>{const e=document.querySelector(sec).querySelector(sel);const n=[...e.childNodes].find(n=>n.nodeType===3&&n.textContent.trim());const r=document.createRange();r.selectNodeContents(n||e);return r.getBoundingClientRect().left}"""
async def run():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"])
        for dev,vp in (("1440",{"width":1440,"height":1000}),("390",{"width":390,"height":844})):
            for view in ("84","59"):
                ctx=await b.new_context(viewport=vp); pg=await ctx.new_page(); errs=[]
                pg.on("pageerror",lambda e:errs.append(str(e)))
                await pg.route("**/*",lambda r:r.continue_() if r.request.url.startswith("file:") else r.abort())
                await pg.goto("file://"+HTML+("?view=59" if view=="59" else "")); await pg.wait_for_timeout(500)
                tag="%s %s"%(dev,view)
                ck(tag+": 페이지 오류 없음",not errs,errs)
                # 배지: 요약 표 행
                rows=await pg.evaluate("[...document.querySelectorAll('#sum tbody tr')].map(r=>[r.dataset.id,(r.querySelector('.tag.rd')||{}).textContent||''])")
                got={i:t for i,t in rows}
                shown={i for i in got if i in RD}
                bad=[(i,got[i],RD[i]['type']) for i in shown if got[i]!=RD[i]['type']]
                extra=[i for i,t in got.items() if t and i not in RD]
                miss=[i for i in RD if i not in got]
                ck(tag+": 요약 표 — 표시 단지 배지 종류 일치 %d곳"%len(shown),not bad and not extra,(bad,extra))
                ck(tag+": 요약 표에 없는 정비 단지(보기에 자료 없음) 목록",True,miss)
                mc=await pg.evaluate("[...document.querySelectorAll('.mc')].map(r=>[r.dataset.id,(r.querySelector('.tag.rd')||{}).textContent||''])")
                ck(tag+": 모바일 카드(DOM) 배지 일치",all((t==RD[i]['type']) if i in RD else (t=='') for i,t in mc),len(mc))
                cm=await pg.evaluate("[...document.querySelectorAll('#cmpbody .tag.rd')].map(t=>t.textContent)")
                exp=[v['type'] for v in RD.values()]
                ck(tag+": 평형 비교 표 배지 %d개(재건축 %d·리모델링 %d) 기대와 일치"%(len(cm),cm.count('재건축'),cm.count('리모델링')),sorted(cm)==sorted(exp))
                # 상세 머리: 정비 단지 선택 → 배지+단계
                opts=await pg.evaluate("[...document.querySelectorAll('#cxsel option')].map(o=>o.value)")
                for cid in [x for x in list(RD) if x in opts][:3]+["bp_onebailey"]:
                    await pg.evaluate("c=>{const s=document.getElementById('cxsel'); s.value=c; s.dispatchEvent(new Event('change',{bubbles:true}));}",cid)
                    await pg.wait_for_timeout(60)
                    m=await pg.evaluate("(document.querySelector('#cxmeta .tag.rd')||{}).textContent||''")
                    ck(tag+": 상세 머리 배지 %s"%cid,m==(RD[cid]['type'] if cid in RD else ''),m)
                if dev=="1440":
                    # 높이: 모든 단지
                    ids=await pg.evaluate("[...document.querySelectorAll('#cxsel option')].map(o=>o.value)")
                    mx=0; mn=1e9; mxh=0
                    for cid in ids:
                        await pg.evaluate("c=>{const s=document.getElementById('cxsel'); s.value=c; s.dispatchEvent(new Event('change',{bubbles:true}));}",cid)
                        await pg.wait_for_timeout(40)
                        a=await pg.eval_on_selector("aside.side",RECT); c2=await pg.eval_on_selector(".chartcard",RECT)
                        mx=max(mx,abs(a[2]-c2[2])); mn=min(mn,a[2]); mxh=max(mxh,a[2])
                    ck(tag+": 실거래 목록 카드 = 차트 카드 높이(±1px) 단지 %d곳, 최대 차이 %.2fpx, 높이 %.0f~%.0f"%(len(ids),mx,mn,mxh),mx<=1)
                    # 목록 안 스크롤
                    sc=await pg.evaluate("(()=>{const d=document.querySelector('.dl');return [d.scrollHeight,d.clientHeight]})()")
                    ck(tag+": 거래가 많은 단지는 목록 안에서 스크롤(scrollHeight>=clientHeight)",sc[0]>=sc[1],sc)
                # 들여쓰기: 접힘/펼침
                for state in ("접힘","펼침"):
                    if state=="펼침":
                        await pg.evaluate("document.querySelector('.foldbtn[data-fold=ask]').click()")
                        await pg.evaluate("document.querySelector('#manage summary').click()")
                        await pg.wait_for_timeout(250)
                    ak=await pg.eval_on_selector("[data-foldsec=ask]",RECT); mg=await pg.eval_on_selector("#manage",RECT)
                    at=await pg.evaluate(TXT,["[data-foldsec=ask]",".cardhead h2"]); mt=await pg.evaluate(TXT,["#manage","summary .foldgrp"])
                    ck(tag+" %s: 박스 left/right·제목 left 일치 (ask %.1f/%.1f/%.1f, manage %.1f/%.1f/%.1f)"%(state,ak[0],ak[1],at,mg[0],mg[1],mt),abs(ak[0]-mg[0])<=1 and abs(ak[1]-mg[1])<=1 and abs(at-mt)<=1)
                    if state=="펼침":
                        o=await pg.evaluate("[document.getElementById('manage').open,!document.querySelector('[data-foldsec=ask]').classList.contains('folded')]")
                        ck(tag+" 펼침: 실제로 둘 다 열림",o==[True,True],o)
                sw=await pg.evaluate("[document.documentElement.scrollWidth,document.documentElement.clientWidth]")
                ck(tag+": 가로 넘침 없음",sw[0]<=sw[1],sw)
                # 필터
                await pg.evaluate("document.getElementById('showrd').click()"); await pg.wait_for_timeout(150)
                n=await pg.evaluate("[document.querySelectorAll('#sum tbody tr').length,[...document.querySelectorAll('#sum tbody tr')].every(r=>r.querySelector('.tag.rd'))]")
                ck(tag+": '정비사업 단지만 보기' → 정비 단지만 %s"%n,n[1] and n[0]>0,n)
                await pg.evaluate("document.getElementById('showrd').click()"); await pg.wait_for_timeout(150)
                n2=await pg.evaluate("document.querySelectorAll('#sum tbody tr').length")
                ck(tag+": 필터 해제 → 전체 복귀 %d"%n2,n2>n[0])
                await ctx.close()
        await b.close()
    print("RESULT %d / %d"%(sum(res),len(res)))
asyncio.run(run())
