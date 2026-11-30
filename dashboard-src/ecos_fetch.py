#!/usr/bin/env python3
"""한국은행 ECOS Open API 수집(공식). 키: 환경변수 ECOS_KEY (없으면 공개 'sample' 키 — 호출당 10건 제한이라 페이지를 나눠 호출).
결과: raw_rates/ecos_raw.json  {series:{id:{...,rows:[[time,value],...]}}, fetched_at}
실패해도 가격 갱신을 막지 않도록 update.py가 예외를 잡는다."""
import json, os, sys, time, datetime, calendar, urllib.request, urllib.parse
KEY = os.environ.get("ECOS_KEY", "sample"); BASE = "https://ecos.bok.or.kr/api"
PAGE = 10 if KEY == "sample" else 1000
KST = datetime.timezone(datetime.timedelta(hours=9))
# id: (표시명, STAT_CODE, 주기, 항목코드[, 항목2], 시작, 설명)
SERIES = {
 "base":   dict(name="한국은행 기준금리", stat="722Y001", cycle="M", item="0101000", start="201205", agg=None, note="월별(ECOS 월 주기 = 해당 월 말 기준금리), 연%"),
 "mortgage": dict(name="예금은행 주택담보대출 금리(신규취급액 기준)", stat="121Y006", cycle="M", item="BECBLA0302", start="201205", agg=None, note="월별, 연%, 신규취급액 기준"),
 "ktb3":   dict(name="국고채 3년 (시장금리 월평균)", stat="721Y001", cycle="M", item="5020000", start="201205", agg=None, note="월평균 수익률(연%)"),
 "ktb5":   dict(name="국고채 5년 (시장금리 월평균)", stat="721Y001", cycle="M", item="5040000", start="201205", agg=None, note="월평균 수익률(연%)"),
}
def get(url, tries=4):
    last = None
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as ex:
            last = ex; time.sleep(1.5*(k+1))
    raise RuntimeError(f"ECOS 호출 실패: {last}")
def end_for(cycle):
    t = datetime.datetime.now(KST).date()
    return t.strftime("%Y%m%d") if cycle == "D" else t.strftime("%Y%m")
def fetch_series(sp):
    rows = []; s = 1; total = None; end = end_for(sp["cycle"])
    while True:
        url = f"{BASE}/StatisticSearch/{KEY}/json/kr/{s}/{s+PAGE-1}/{sp['stat']}/{sp['cycle']}/{sp['start']}/{end}/{sp['item']}"
        d = get(url)
        if "RESULT" in d and "StatisticSearch" not in d:
            code = d["RESULT"].get("CODE")
            if code == "INFO-200" and rows: break
            raise RuntimeError(f"{sp['stat']} {sp['item']}: {code} {d['RESULT'].get('MESSAGE','')[:80]}")
        b = d["StatisticSearch"]; total = b["list_total_count"]
        rows += [[x["TIME"], x["DATA_VALUE"], x["UNIT_NAME"], x["ITEM_NAME1"], x["STAT_NAME"]] for x in b["row"]]
        s += PAGE
        if s > total: break
    if len(rows) != total: raise RuntimeError(f"{sp['item']}: 행 수 {len(rows)} ≠ 총 {total}")
    return rows

def fetch_base_daily(base):
    """기준금리 일별(722Y001 D). 월별 값이 바뀐 달 + 첫 달 + 이번 달만 받아 결정일 계단을 만든다. 실패는 호출 쪽이 잡는다."""
    if not base or not base.get("rows"): raise RuntimeError("월별 기준금리가 없어 일별을 받을 수 없음")
    monthly = [(t, float(v)) for t, v in base["rows"]]
    months = [monthly[0][0]]
    for i in range(1, len(monthly)):
        if monthly[i][1] != monthly[i-1][1]: months.append(monthly[i][0])
    now = datetime.datetime.now(KST).date()
    cur, prev = now.strftime("%Y%m"), (now.replace(day=1) - datetime.timedelta(days=1)).strftime("%Y%m")
    for m in (cur, prev):
        if m not in months: months.append(m)
    def one(ym):
        y, m = int(ym[:4]), int(ym[4:6]); last = calendar.monthrange(y, m)[1]
        start, end, rows, s, total = f"{ym}01", f"{ym}{last:02d}", [], 1, None
        while True:
            url = f"{BASE}/StatisticSearch/{KEY}/json/kr/{s}/{s+PAGE-1}/722Y001/D/{start}/{end}/0101000"
            d = get(url)
            if "RESULT" in d and "StatisticSearch" not in d:
                if d["RESULT"].get("CODE") == "INFO-200": return ym, []
                raise RuntimeError(f"{ym}: {d['RESULT'].get('CODE')} {d['RESULT'].get('MESSAGE','')[:80]}")
            b = d["StatisticSearch"]; total = b["list_total_count"]
            rows += [[x["TIME"], float(x["DATA_VALUE"])] for x in b["row"]]
            s += PAGE
            if s > total: break
        if len(rows) != total: raise RuntimeError(f"{ym}: 행 수 {len(rows)} ≠ {total}")
        return ym, rows
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(6) as ex:
        results = list(ex.map(one, months))
    by = {ym: rows for ym, rows in results}
    mismatches = []
    for t, v in monthly:
        if t in by and by[t] and abs(by[t][-1][1] - v) > 1e-9:
            mismatches.append([t, v, by[t][-1][1]])
    if mismatches: raise RuntimeError("일별 월말 값이 월 주기와 다름: " + json.dumps(mismatches))
    all_days = []
    for ym in sorted(by): all_days.extend(by[ym])
    all_days.sort(key=lambda x: x[0])
    if not all_days: raise RuntimeError("일별 기준금리 행이 없음")
    steps = []
    for t, v in all_days:
        iso = f"{t[:4]}-{t[4:6]}-{t[6:8]}"
        if not steps or v != steps[-1][1]: steps.append([iso, v])
    def iso(t): return f"{t[:4]}-{t[4:6]}-{t[6:8]}"
    return {"stat":"722Y001","cycle":"D","item":"0101000","steps":steps,
            "daily_first":iso(all_days[0][0]), "daily_last":iso(all_days[-1][0]),
            "n_days":len(all_days), "months_fetched":months}

def main(outdir):
    os.makedirs(outdir, exist_ok=True); out = {"fetched_at": datetime.datetime.now(KST).isoformat(timespec="seconds"), "key": "sample" if KEY == "sample" else "user-key", "series": {}}
    errs = {}
    for sid, sp in SERIES.items():
        try:
            rows = fetch_series(sp); print(sid, len(rows), rows[0][:2], rows[-1][:2], file=sys.stderr)
            out["series"][sid] = {**{k: sp[k] for k in ("name", "stat", "cycle", "item", "note")}, "unit": rows[0][2], "item_name": rows[0][3], "stat_name": rows[0][4], "rows": [[r[0], r[1]] for r in rows]}
        except Exception as ex:
            errs[sid] = str(ex); print("FAIL", sid, ex, file=sys.stderr)
    out["errors"] = errs
    if not out["series"]: raise RuntimeError("금리 수집 전부 실패: " + json.dumps(errs, ensure_ascii=False))
    try:
        out["daily_base"] = fetch_base_daily(out["series"].get("base"))
        print("daily_base", len(out["daily_base"].get("steps") or []), out["daily_base"].get("daily_last"), file=sys.stderr)
    except Exception as ex:
        errs["base_daily"] = str(ex); out["errors"] = errs
        print("FAIL base_daily", ex, file=sys.stderr)
    tmp = os.path.join(outdir, "ecos_raw.json.tmp"); json.dump(out, open(tmp, "w", encoding="utf-8"), ensure_ascii=False); os.replace(tmp, os.path.join(outdir, "ecos_raw.json"))
    return out
if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "raw_rates"))
