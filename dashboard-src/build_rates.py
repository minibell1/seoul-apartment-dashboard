#!/usr/bin/env python3
"""raw_rates/ecos_raw.json → data/rates_data.json (대시보드 내장용, 월별 금리). 검증 실패 시 예외(기존 파일 유지는 update.py가 담당).
저장 형식: series[id] = {name, stat, item, unit, note, first:'YYYY-MM', last:'YYYY-MM', v:[월별 값 또는 null, ...]}  (first부터 연속 월)"""
import json, os, hashlib, datetime
KST = datetime.timezone(datetime.timedelta(hours=9))
LABEL = {"base": "한국은행 기준금리", "mortgage": "예금은행 주택담보대출 금리", "ktb3": "국고채 3년", "ktb5": "국고채 5년"}
SHORT = {"base": "기준금리", "mortgage": "주담대", "ktb3": "국고채3년", "ktb5": "국고채5년"}
DETAIL = {"base": "한국은행 기준금리 (ECOS 722Y001, 결정일 일별 계단; 상관 계산은 월말 값)", "mortgage": "예금은행 신규취급액 기준 주택담보대출 금리, 월 (ECOS 121Y006)",
          "ktb3": "국고채(3년) 시장금리 월평균 (ECOS 721Y001)", "ktb5": "국고채(5년) 시장금리 월평균 (ECOS 721Y001)"}
def ym(t): return f"{t[:4]}-{t[4:6]}"
def nxt(m):
    y, mo = int(m[:4]), int(m[5:]); t = y*12+mo; return f"{t//12:04d}-{t%12+1:02d}"
def build(rawpath, outpath):
    raw = json.load(open(rawpath, encoding="utf-8")); out = {"fetched_at": raw["fetched_at"], "built_at": datetime.datetime.now(KST).isoformat(timespec="seconds"),
        "source": "한국은행 경제통계시스템(ECOS) Open API", "api_key_kind": raw.get("key"), "series": {}, "errors": raw.get("errors", {})}
    for sid in ("base", "mortgage", "ktb3", "ktb5"):
        s = raw["series"].get(sid)
        if not s: continue
        rows = {}
        for t, v in s["rows"]:
            m = ym(t)
            if m in rows: raise ValueError(f"{sid}: 월 중복 {m}")
            try: x = float(str(v).replace(",", ""))
            except Exception: raise ValueError(f"{sid} {m}: 숫자가 아닌 값 {v!r}")
            if not (-1 <= x <= 20): raise ValueError(f"{sid} {m}: 범위 밖 값 {x}")
            rows[m] = x
        ms = sorted(rows); first, last = ms[0], ms[-1]
        if len(ms) < 120: raise ValueError(f"{sid}: 관측 월 수가 너무 적음({len(ms)})")
        v = []; m = first
        while m <= last: v.append(rows.get(m)); m = nxt(m)
        rec = {"name": LABEL[sid], "short": SHORT[sid], "detail": DETAIL[sid], "stat": s["stat"], "item": s["item"], "item_name": s.get("item_name"), "stat_name": s.get("stat_name"),
               "unit": s["unit"], "first": first, "last": last, "v": v, "cycle": s.get("cycle","M")}
        out["series"][sid] = rec
    # 기준금리 일별 결정일 계단
    daily = raw.get("daily_base")
    if not daily:
        side = os.path.join(os.path.dirname(rawpath), "ecos_base_daily.json")
        if os.path.exists(side):
            daily = json.load(open(side, encoding="utf-8"))
    if daily and daily.get("steps") and "base" in out["series"]:
        steps = daily["steps"]
        if any(not (isinstance(a,str) and a[4]=="-" and isinstance(b,(int,float))) for a,b in steps):
            raise ValueError("daily steps 형식 오류")
        # 월말 검증: 해당 월 마지막 계단 값 == 월 주기
        b = out["series"]["base"]
        # already checked in fetch; re-state metadata
        b["steps"] = steps
        b["daily_first"] = daily.get("daily_first") or steps[0][0]
        b["daily_last"] = daily.get("daily_last") or steps[-1][0]
        b["detail"] = DETAIL["base"]
        if daily.get("month_end_mismatches"):
            raise ValueError("일별 월말 값이 월 주기와 다름: " + json.dumps(daily["month_end_mismatches"]))
    if not out["series"]: raise ValueError("금리 시계열 없음")
    out["rates_last"] = max(x["last"] for x in out["series"].values())
    if out["series"].get("base",{}).get("daily_last"):
        out["rates_daily_last"] = out["series"]["base"]["daily_last"]
    out["content_hash"] = hashlib.sha256(json.dumps(out["series"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    tmp = outpath + ".tmp"; json.dump(out, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":")); os.replace(tmp, outpath)
    return out
if __name__ == "__main__":
    HERE = os.path.dirname(os.path.abspath(__file__))
    o = build(os.path.join(HERE, "raw_rates", "ecos_raw.json"), os.path.join(HERE, "data", "rates_data.json"))
    print({k: (v["first"], v["last"], len(v["v"])) for k, v in o["series"].items()}, o["rates_last"], o["content_hash"])
