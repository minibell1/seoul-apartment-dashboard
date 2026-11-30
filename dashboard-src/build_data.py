#!/usr/bin/env python3
"""raw/*.json (R-ONE 원자료) → data/dashboard_data.json (대시보드 내장용 압축 데이터) + 검증 보고서.

검증 실패 시 예외를 던지고 아무 파일도 덮어쓰지 않는다.
"""
import json, sys, os, datetime, hashlib

NOTES = {
 "C_성남시_분당구": "성남시 분당구 전체 지수입니다. 판교를 포함하지만 판교 단독 지수가 아닙니다.",
 "C_안양시_동안구": "안양시 동안구 전체 지수입니다. 평촌을 포함하지만 평촌만의 지수가 아닙니다.",
 "C_인천_연수구": "인천 연수구 전체 지수입니다. 송도를 포함하지만 송도만의 지수가 아닙니다.",
 "C_수원시_영통구": "수원시 영통구 전체 지수입니다. 광교 일부를 포함하지만 광교 단독 지수가 아닙니다.",
 "C_용인시_수지구": "용인시 수지구 전체 지수입니다. 광교 일부를 포함하지만 광교 단독 지수가 아닙니다.",
 "C_화성시_동탄구": "화성시 구 설치 이후 공표가 시작된 짧은 시계열입니다. 이전 기간은 결측이며 화성시 지수를 이어 붙이지 않았습니다.",
 "C_인천_검단구": "인천 행정체제 개편(검단구 신설) 이후 공표가 시작된 짧은 시계열입니다. 이전 기간은 결측입니다.",
 "C_화성시": "화성시 전체 지수입니다(동탄구 등 하위 구 포함).",
 "L_세종": "세종 지수는 2012-11-26부터 공표됩니다.",
 "SEOUL": "한국부동산원이 공표한 서울 전체 지수입니다(25개 구 단순평균 아님).",
 "SEOUL_N": "공식 권역 지수: 강북 14개 구(도심·동북·서북권).",
 "SEOUL_S": "공식 권역 지수: 강남 11개 구(서남·동남권).",
 "CAP": "공식 수도권 지수(서울·인천·경기).",
}
ADDED = {"SEOUL_N","SEOUL_S"}

def num(v):
    if v is None: return None
    s = str(v).replace(",","").strip()
    if s in ("","-"): return None
    return float(s)

def build(rawdir, outpath):
    w = json.load(open(os.path.join(rawdir,"weekly_raw.json"),encoding="utf-8"))
    m = json.load(open(os.path.join(rawdir,"monthly_raw.json"),encoding="utf-8"))
    meta = json.load(open(os.path.join(rawdir,"meta_raw.json"),encoding="utf-8"))
    periods = sorted(w["dates"]); dates = [w["dates"][p] for p in periods]
    rep = []; errs = []
    # update.py가 같은 기준시점의 기존 값으로 채운 주(소수 넷째 자리 정밀도) — 처음 수집 때 이미 검증됨, 경계 포함 증감률 재대조 생략
    filled = set(w.get("filled_dates") or [])
    # 날짜 검증
    dd = [datetime.date.fromisoformat(x) for x in dates]
    if len(set(dd)) != len(dd): errs.append("중복 날짜")
    if dd != sorted(dd): errs.append("날짜 정렬 오류")
    if any(x.weekday()!=0 for x in dd): errs.append("월요일이 아닌 기준일 존재")
    gaps = [(dd[i-1].isoformat(), dd[i].isoformat()) for i in range(1,len(dd)) if (dd[i]-dd[i-1]).days != 7]
    rep.append(f"주간 관측일 {len(dates)}개: {dates[0]} ~ {dates[-1]} / 중복 0 / 7일 간격이 아닌 구간 {len(gaps)}개 {gaps}")
    mper = sorted(m["dates"]); mlast = m["end_id"]
    regions = []
    regmeta = meta["regions"]
    seoul_gu = [r for r in regmeta if r["group"]=="seoul"]
    if len(seoul_gu) != 25: errs.append(f"서울 구 개수 {len(seoul_gu)}")
    pr_checked = pr_bad = 0
    for r in regmeta:
        k = r["key"]; wr = w["regions"].get(k)
        if wr is None: errs.append("주간 지역 누락 "+r["name"]); continue
        od = [num(wr["od"].get(p)) for p in periods]
        pr = [num(wr["pr"].get(p)) for p in periods]
        first = next((i for i,v in enumerate(od) if v is not None), None)
        if first is None: errs.append("주간 값 없음 "+r["name"]); continue
        prev = None
        for i in range(len(od)):
            if od[i] is None:
                if pr[i] is not None: errs.append(f"{r['name']} {dates[i]} 지수 없음·증감률 있음")
                prev = None; continue
            if prev is None:
                pr[i] = None   # 첫 관측(직전 관측 없음): R-ONE은 0으로 표시하나 비교 대상이 없으므로 결측 처리
            elif dates[i] in filled or dates[prev] in filled:
                pass
            else:
                c = round((od[i]/od[prev]-1)*100 + 1e-12, 2); pr_checked += 1
                if pr[i] is None or abs(c-pr[i]) > 0.0051: pr_bad += 1
            prev = i
        internal_null = sum(1 for v in od[first:] if v is None)
        # 압축: 지수 ×1e4 정수 차분, 증감률 ×100 정수
        enc_i = []; last = 0
        for v in od[first:]:
            if v is None: enc_i.append(""); continue
            iv = round(v*10000); enc_i.append(str(iv-last)); last = iv
        enc_p = ["" if v is None else str(round(v*100)) for v in pr[first:]]
        mr = m["regions"].get(k); price = None; pmonth = None
        if mr:
            pv = num(mr["od"].get(mlast))
            if pv is not None: price = round(pv, 1); pmonth = mlast
        if r["group"] == "seoul" and price is None: errs.append("서울 구 평균가격 누락 "+r["name"])
        regions.append({"k":k,"n":r["name"],"g":r["group"],"path":r["wpath"].replace("서울특별시","서울").replace(">"," › "),
                        "f":first,"i":",".join(enc_i),"p":",".join(enc_p),"price":price,"pm":pmonth,
                        "note":NOTES.get(k,""),"added":k in ADDED})
        rep.append(f"{r['name']}: 첫 관측 {dates[first]} / 관측 {len(od)-first-internal_null}개 / 내부 결측 {internal_null} / 최신 지수 {od[-1]} / 최신 주간 {pr[-1]} / 평균가격({mlast}) {price}")
    rep.insert(1, f"공식 전기대비증감률 대조: {pr_checked}건 중 불일치 {pr_bad}건 (지수 원정밀도로 재계산, 소수 둘째 자리 기준)")
    if pr_bad: errs.append(f"전기대비증감률 불일치 {pr_bad}건")
    if errs: raise RuntimeError("검증 실패: " + "; ".join(errs))
    fetched = meta["fetched_at_kst"]
    ref_date = datetime.date.fromisoformat(dates[-1])
    sched_pub = ref_date + datetime.timedelta(days=3)  # 공표일정: 매주 목요일
    my, mm = int(mlast[:4]), int(mlast[4:])
    data = {
      "version": 1,
      "weekly": {"statbl": w["statbl"], "name": meta.get(w["statbl"],{}).get("statblNm"), "base": meta.get(w["statbl"],{}).get("rpstuiNm"),
                 "first": dates[0], "last": dates[-1], "count": len(dates), "gaps": gaps,
                 "scheduled_release": sched_pub.isoformat(), "release_rule": "R-ONE 연간통계공표일정: 전국주택가격동향조사(주간) 매주 목요일"},
      "monthly": {"statbl": m["statbl"], "name": meta.get(m["statbl"],{}).get("statblNm"), "unit": m.get("unit") or "천원",
                  "month": mlast, "month_label": f"{my}년 {mm}월", "release_rule": "R-ONE 연간통계공표일정: 전국주택가격동향조사(월간) 익월 15일경"},
      "fetched_at": fetched,
      "built_at": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds"),
      "dates": dates,
      "regions": regions,
    }
    blob = json.dumps(data, ensure_ascii=False, separators=(",",":"))
    content_hash = hashlib.sha256(json.dumps({"d":dates,"r":[(x["k"],x["f"],x["i"],x["p"],x["price"],x["pm"]) for x in regions]},ensure_ascii=False).encode()).hexdigest()[:16]
    data["content_hash"] = content_hash
    blob = json.dumps(data, ensure_ascii=False, separators=(",",":"))
    tmp = outpath + ".tmp"
    open(tmp,"w",encoding="utf-8").write(blob); os.replace(tmp, outpath)
    open(os.path.splitext(outpath)[0]+"_validation.txt","w",encoding="utf-8").write("\n".join(rep)+"\n")
    return data, rep

if __name__ == "__main__":
    d, rep = build(sys.argv[1] if len(sys.argv)>1 else "raw", sys.argv[2] if len(sys.argv)>2 else "data/dashboard_data.json")
    print("\n".join(rep[:3])); print("hash", d["content_hash"], "size", os.path.getsize(sys.argv[2] if len(sys.argv)>2 else "data/dashboard_data.json"))
