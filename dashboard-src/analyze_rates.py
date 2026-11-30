#!/usr/bin/env python3
"""서울 아파트 가격(공식 주간지수)과 ECOS 금리의 상관 분석 → data/rate_analysis.json
- 가격: 서울 주간 매매가격지수. 월 대표값 = 그 달 마지막 관측일 지수, YoY = 52주(364일 전 관측) 대비 변화율(그 달 마지막 관측일 기준, 364일 전 관측이 없으면 그 달의 직전 관측일 사용)
- 금리: ECOS 월별 값(기준금리=월말, 국고채·주담대=월 값). 가격(t) vs 금리(t-L), L=0..12개월(금리가 L개월 앞섬)
- 상관: 피어슨. (A) 서울 YoY vs 금리 수준 (B) 서울 지수 수준 vs 금리 수준(참고) (C) 서울 YoY vs 금리 12개월 변화(참고)"""
import json, os, math, datetime, sys
HERE = os.path.dirname(os.path.abspath(__file__))
def dn(s): y,m,d = map(int,s.split("-")); return datetime.date(y,m,d).toordinal()
def load_price(data):
    n = len(data["dates"]); r = next(x for x in data["regions"] if x["k"]=="SEOUL"); idx=[None]*n; last=0
    for j,v in enumerate(r["i"].split(",")):
        if v!="": last+=int(v); idx[r["f"]+j]=last/1e4
    day=[dn(d) for d in data["dates"]]; pos={d:i for i,d in enumerate(day)}
    months={}
    for i,d in enumerate(data["dates"]): months.setdefault(d[:7],[]).append(i)
    lvl={}; yoy={}
    for m,ii in months.items():
        e=ii[-1]; lvl[m]=idx[e]
        for k in reversed(ii):
            j=pos.get(day[k]-364)
            if j is not None and idx[j] and idx[k]: yoy[m]=(idx[k]/idx[j]-1)*100; break
    return lvl,yoy
def pearson(a,b):
    p=[(x,y) for x,y in zip(a,b) if x is not None and y is not None]
    n=len(p)
    if n<24: return None,n
    mx=sum(x for x,_ in p)/n; my=sum(y for _,y in p)/n
    sxx=sum((x-mx)**2 for x,_ in p); syy=sum((y-my)**2 for _,y in p); sxy=sum((x-mx)*(y-my) for x,y in p)
    return (sxy/math.sqrt(sxx*syy) if sxx>0 and syy>0 else None),n
def addm(m,k):
    y,mo=int(m[:4]),int(m[5:]); t=y*12+mo-1+k; return f"{t//12:04d}-{t%12+1:02d}"
def build(data,raw):
    lvl,yoy=load_price(data); res={"method":{}, "series":{}, "months":[]}
    allm=sorted(lvl); res["price_months"]=[allm[0],allm[-1]]
    out={}
    for sid,s in raw["series"].items():
        rate={f"{t[:4]}-{t[4:6]}":float(v) for t,v in s["rows"]}
        r12={m:(rate[m]-rate[addm(m,-12)]) for m in rate if addm(m,-12) in rate}
        rows=[]
        for L in range(0,13):
            ms=[m for m in allm if m>="2012-05"]
            def col(f): return [f.get(addm(m,-L)) for m in ms]
            cA,nA=pearson([yoy.get(m) for m in ms],col(rate))
            cB,nB=pearson([lvl.get(m) for m in ms],col(rate))
            cC,nC=pearson([yoy.get(m) for m in ms],col(r12))
            rows.append({"lag":L,"yoy_vs_level":cA,"n_yoy":nA,"level_vs_level":cB,"n_level":nB,"yoy_vs_rate12":cC,"n_c":nC})
        out[sid]={"name":s["name"],"stat":s["stat"],"item":s["item"],"unit":s["unit"],"first":min(rate),"last":max(rate),"lags":rows}
    res["rates"]=out; return res
if __name__=="__main__":
    data=json.load(open(os.path.join(HERE,"data","dashboard_data.json"),encoding="utf-8")); raw=json.load(open(os.path.join(HERE,"raw_rates","ecos_raw.json"),encoding="utf-8"))
    res=build(data,raw); json.dump(res,open(os.path.join(HERE,"data","rate_analysis.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    for sid,o in res["rates"].items():
        print("==",sid,o["name"],o["first"],o["last"])
        for r in o["lags"]:
            f=lambda v:"  n/a " if v is None else f"{v:+.3f}"
            print(f" L{r['lag']:>2}  YoY~level {f(r['yoy_vs_level'])} (n={r['n_yoy']})   level~level {f(r['level_vs_level'])}   YoY~Δrate12 {f(r['yoy_vs_rate12'])}")
