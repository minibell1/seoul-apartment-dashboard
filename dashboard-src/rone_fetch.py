#!/usr/bin/env python3
"""한국부동산원 R-ONE 공식 통계 수집기 (표준 라이브러리만 사용).

- 주간 아파트 매매가격지수 (STATBL_ID=T244183132827305, 주기 WK)
  * 원자료(OD, 지수 원정밀도) + 공식 '전기대비증감률'(PR, R-ONE 표시값)
- 월간 아파트 평균매매가격 (STATBL_ID=A_2024_00060, 주기 MM, 단위 천원)

R-ONE 통계조회 화면(easyStatPage)이 사용하는 공개 조회 엔드포인트를 그대로 호출한다.
출력: <outdir>/weekly_raw.json, <outdir>/monthly_raw.json, <outdir>/meta_raw.json
"""
import json, sys, time, urllib.request, urllib.parse, http.cookiejar, ssl, os, datetime

BASE = "https://www.reb.or.kr/r-one"
WK = "T244183132827305"
MM = "A_2024_00060"

# (key, 표시명, 그룹, 주간 경로, 월간 경로)
REGIONS = [
 # 비교 기준
 ("KR","전국","bench","전국","전국"),
 ("CAP","수도권","bench","수도권","수도권"),
 ("SEOUL","서울","bench","서울특별시","서울특별시"),
 ("SEOUL_N","서울 강북지역(14개구)","bench","서울특별시>강북지역","서울특별시>강북지역"),
 ("SEOUL_S","서울 강남지역(11개구)","bench","서울특별시>강남지역","서울특별시>강남지역"),
 ("GG","경기","bench","경기도","경기도"),
 ("IC","인천","bench","인천광역시","인천광역시"),
]
SEOUL_GU = {"도심권":["종로구","중구","용산구"],
 "동북권":["성동구","광진구","동대문구","중랑구","성북구","강북구","도봉구","노원구"],
 "서북권":["은평구","서대문구","마포구"],
 "서남권":["양천구","강서구","구로구","금천구","영등포구","동작구","관악구"],
 "동남권":["서초구","강남구","송파구","강동구"]}
for gw,gus in SEOUL_GU.items():
    half = "강북지역" if gw in ("도심권","동북권","서북권") else "강남지역"
    for g in gus:
        p=f"서울특별시>{half}>{gw}>{g}"
        REGIONS.append(("S_"+g, g, "seoul", p, p))
CAPITAL = [
 ("과천시","경기도>경부1권>과천시"),("성남시 분당구","경기도>경부1권>성남시>분당구"),
 ("성남시 수정구","경기도>경부1권>성남시>수정구"),("용인시 수지구","경기도>경부2권>용인시>수지구"),
 ("용인시 기흥구","경기도>경부2권>용인시>기흥구"),("안양시 동안구","경기도>경부1권>안양시>동안구"),
 ("광명시","경기도>서해안권>광명시"),("하남시","경기도>동부1권>하남시"),("의왕시","경기도>경부1권>의왕시"),
 ("수원시 영통구","경기도>경부2권>수원시>영통구"),("화성시","경기도>서해안권>화성시"),
 ("화성시 동탄구","경기도>서해안권>화성시>동탄구"),("고양시 일산동구","경기도>경의권>고양시>일산동구"),
 ("고양시 일산서구","경기도>경의권>고양시>일산서구"),("고양시 덕양구","경기도>경의권>고양시>덕양구"),
 ("구리시","경기도>동부1권>구리시"),("남양주시","경기도>동부1권>남양주시"),("김포시","경기도>경의권>김포시"),
 ("인천 연수구","인천광역시>연수구"),("인천 검단구","인천광역시>검단구"),
]
for n,p in CAPITAL: REGIONS.append(("C_"+n.replace(" ","_"), n, "capital", p, p))
LOCAL = [("부산 해운대구","부산광역시>동부산광역시권>해운대구"),("부산 수영구","부산광역시>중부산광역시권>수영구"),
 ("대구 수성구","대구광역시>수성구"),("대전 유성구","대전광역시>유성구"),("세종","세종특별자치시")]
for n,p in LOCAL: REGIONS.append(("L_"+n.replace(" ","_"), n, "local", p, p))

REGMAP = {r[0]:r for r in REGIONS}
VIEWNM = {}
ORDER = {}
CTX = ssl.create_default_context()
try: CTX.maximum_version = ssl.TLSVersion.TLSv1_2   # R-ONE 서버는 TLS1.3 핸드셰이크를 거부하는 경우가 있음
except Exception: pass
CJ = http.cookiejar.CookieJar()
OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CJ), urllib.request.HTTPSHandler(context=CTX))
OPENER.addheaders = [("User-Agent","Mozilla/5.0 (seoul-apt-dashboard updater)"),("X-Requested-With","XMLHttpRequest")]

def req(path, data=None, tries=4, timeout=120):
    url = BASE + path
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    last = None
    for i in range(tries):
        try:
            with OPENER.open(url, body, timeout=timeout) as r:
                raw = r.read().decode("utf-8")
            if data is not None and raw.lstrip().startswith("<"):
                raise RuntimeError("HTML 오류 응답: " + path)
            return raw
        except Exception as e:
            last = e; time.sleep(2 + 3*i)
    raise RuntimeError(f"요청 실패 {path}: {last}")

def tree(statbl, cycle):
    d = json.loads(req("/portal/stat/statEasyItmJson.do", {"statblId":statbl,"itmTag":"C","dtacycleCd":cycle}))["data"]
    by = {x["datano"]:x for x in d}
    out = {}
    for i0,x in enumerate(d):
        ORDER[(statbl,x["datano"])] = i0
        n=[x["itmNm"]]; y=x
        while y["parDatano"] and y["parDatano"] in by:
            y=by[y["parDatano"]]; n.append(y["itmNm"])
        path=">".join(reversed(n))
        out.setdefault(path, []).append(x["datano"]); VIEWNM[(statbl,x["datano"])] = (x.get("viewItmNm") or x["itmNm"]).strip()
    return out

def item_id(statbl, cycle):
    d = json.loads(req("/portal/stat/statEasyItmJson.do", {"statblId":statbl,"itmTag":"I","dtacycleCd":cycle}))["data"]
    return d[0]["datano"], d[0].get("uiNm")

def range_(statbl, cycle):
    d = json.loads(req("/portal/stat/statWrtTimeOption.do", {"statblId":statbl,"dtacycleCd":cycle}))["data"]
    return d[0]["dtaStart"], d[-1]["dtaEnd"]

def fetch(statbl, cycle, itm, clss, start, end, advs):
    p = {"statblId":statbl,"dtacycleCd":cycle,"wrttimeType":"B",
         "wrttimeStartYear":start[:4],"wrttimeStartQt":start[4:],"wrttimeEndYear":end[:4],"wrttimeEndQt":end[4:],
         "wrttimeOrder":"A","viewLocOpt":"B","chkItms":str(itm),"chkClss":",".join(map(str,clss)),
         "dtadvsVal":advs,"deviceType":"P","callSheet":"IB8","dmPointVal":"6"}
    hdr = json.loads(req("/portal/stat/statTargetItmList.do", p))["data"]
    cols = [c["SaveName"] for c in hdr["Cols"]]
    labels = hdr["Text"][0]
    col2date = {c:labels[i] for i,c in enumerate(cols) if c.startswith("COL_")}
    data = json.loads(req("/portal/stat/sttsDataPreviewList.do", p))
    if data.get("RESULT",{}).get("CODE") != 0: raise RuntimeError("데이터 조회 오류 "+str(data.get("RESULT")))
    return col2date, data["DATA"]

def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    req("/portal/stat/easyStatPage/%s.do" % WK)   # 세션 쿠키
    fetched_at = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")
    meta = {"fetched_at_kst": fetched_at}
    for statbl in (WK, MM):
        try:
            m = json.loads(req("/portal/stat/selectEasyStatDtl.do", {"statblId":statbl}))["data"]["DATA"]
            meta[statbl] = {"statblNm":m.get("statblNm"),"rpstuiNm":m.get("rpstuiNm"),"cateFullnm":m.get("cateFullnm")}
        except Exception as e:
            meta[statbl] = {"error": str(e)}
    # ---- weekly ----
    wt = tree(WK,"WK"); witm,_ = item_id(WK,"WK"); ws,we = range_(WK,"WK")
    meta["weekly_range"] = [ws,we]
    sel = []; missing=[]
    for key,name,grp,wp,mp in REGIONS:
        ids = wt.get(wp)
        if not ids: missing.append(name); continue
        sel.append((key, ids[0]))
    weekly = {"statbl":WK,"start_id":ws,"end_id":we,"regions":{},"missing_regions":missing,"dates":None}
    BATCH=6
    for i in range(0,len(sel),BATCH):
        chunk = sorted(sel[i:i+BATCH], key=lambda t: ORDER[(WK,t[1])])
        col2date, rows = fetch(WK,"WK",witm,[c for _,c in chunk],ws,we,"OD,PR")
        # 행은 chkClss 순서와 무관할 수 있으므로 CATE 이름으로 매칭 → datano 순서대로 반환되는지 확인
        periods = sorted({c[4:10] for c in col2date})
        dates = {p: col2date["COL_%s%sOD" % (p, witm)] for p in periods if ("COL_%s%sOD" % (p, witm)) in col2date}
        if weekly["dates"] is None: weekly["dates"] = dates
        elif weekly["dates"] != dates: raise RuntimeError("배치 간 날짜 축 불일치")
        if len(rows) != len(chunk): raise RuntimeError(f"행 수 불일치 {len(rows)} vs {len(chunk)}")
        for (key,cid),row in zip(chunk, rows):
            leaf = [v for k,v in sorted(row.items()) if k.startswith("CATE")]
            if not leaf or leaf[-1].strip() != VIEWNM[(WK,cid)]:
                raise RuntimeError(f"지역 매칭 실패 {key}: {leaf} vs {VIEWNM[(WK,cid)]}")
            od = {p: row.get("COL_%s%sOD"%(p,witm)) for p in periods}
            pr = {p: row.get("COL_%s%sPR"%(p,witm)) for p in periods}
            weekly["regions"][key] = {"cls":cid,"cate":leaf,"od":od,"pr":pr}
        print(f"weekly {i+len(chunk)}/{len(sel)}", file=sys.stderr)
        time.sleep(1)
    # ---- monthly ----
    mt = tree(MM,"MM"); mitm,unit = item_id(MM,"MM"); ms,me = range_(MM,"MM")
    meta["monthly_range"]=[ms,me]; meta["monthly_unit"]=unit
    # 최근 24개월만 사용 (정렬·표시는 최신월만 필요)
    y,mo = int(me[:4]), int(me[4:]); y2,mo2 = (y-2, mo) 
    mstart = "%04d%02d" % (y2, mo2)
    msel=[]; mmiss=[]
    for key,name,grp,wp,mp in REGIONS:
        ids = mt.get(mp)
        if not ids: mmiss.append(name); continue
        msel.append((key, ids[-1] if len(ids)>1 else ids[0]))
    monthly = {"statbl":MM,"unit":unit,"start_id":mstart,"end_id":me,"regions":{},"missing_regions":mmiss,"dates":None}
    for i in range(0,len(msel),15):
        chunk=sorted(msel[i:i+15], key=lambda t: ORDER[(MM,t[1])])
        col2date, rows = fetch(MM,"MM",mitm,[c for _,c in chunk],mstart,me,"OD")
        periods = sorted({c[4:10] for c in col2date})
        monthly["dates"] = {p: col2date["COL_%s%sOD"%(p,mitm)] for p in periods}
        if len(rows)!=len(chunk): raise RuntimeError("월간 행 수 불일치")
        for (key,cid),row in zip(chunk,rows):
            leaf=[v for k,v in sorted(row.items()) if k.startswith("CATE")]
            if not leaf or leaf[-1].strip() != VIEWNM[(MM,cid)]:
                raise RuntimeError(f"월간 지역 매칭 실패 {key}: {leaf}")
            monthly["regions"][key]={"cls":cid,"cate":leaf,"od":{p:row.get("COL_%s%sOD"%(p,mitm)) for p in periods}}
        time.sleep(1)
    reg_meta = [{"key":k,"name":n,"group":g,"wpath":wp,"mpath":mp} for k,n,g,wp,mp in REGIONS]
    meta["regions"]=reg_meta
    for fn,obj in (("weekly_raw.json",weekly),("monthly_raw.json",monthly),("meta_raw.json",meta)):
        with open(os.path.join(outdir,fn),"w",encoding="utf-8") as f: json.dump(obj,f,ensure_ascii=False)
    print("OK", ws, we, ms, me, "missing:", missing, mmiss, file=sys.stderr)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv)>1 else "raw")
