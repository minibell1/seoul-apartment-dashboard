#!/usr/bin/env python3
"""네이버부동산(fin.land) 일일 호가 확인 결과를 검증해 CSV에 덧붙이고 complexes.html을 다시 만든다.

  python3 ingest_naver.py data/naver_daily/YYYY-MM-DD.json            # 검증 → 추가 → 빌드
  python3 ingest_naver.py data/naver_daily/YYYY-MM-DD.json --dry-run  # 검증만
  옵션: --no-build, --accept-outlier <complex_id>(사람이 화면을 다시 확인한 뒤에만, 여러 번 가능)

검증(하나라도 실패하면 아무것도 쓰지 않음, 종료 코드 2):
  - naver_targets.json의 27개 단지가 빠짐없이·중복 없이 있음
  - 날짜 형식, 미래 날짜 아님, CSV에 같은 날짜·단지 행이 이미 없음(추가 전용)
  - read_at = 'YYYY-MM-DD HH:MM KST', 날짜가 파일 날짜와 같고 지금+10분보다 늦지 않음
  - 가격은 만원 정수, 3억~300억(30000~3000000). 억 단위로 적은 듯하면 안내
  - 10배 오류 방지: 직전 기록 대비 1/3배 미만·3배 초과면 거부, 최근 실거래 대비도 같은 기준
  - second_price ≥ lowest, count_at_lowest 1 이상·header_count 이하, 매물 0건이면 가격 null
"""
import argparse, csv, io, json, os, re, sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
TARGETS = os.path.join(HERE, "naver_targets.json")
DATA = os.path.join(HERE, "data")
CSV_MAIN = os.path.join(DATA, "naver_asks_daily.csv")
CSV_EXTRA = os.path.join(DATA, "naver_asks_daily_extra.csv")
DEALS_JSON = os.path.join(DATA, "complexes_data.json")
SOURCE = "네이버부동산(fin.land)"
COLS = ["date", "complex_id", "header_count", "lowest_ask_manwon", "lowest_dong", "lowest_type", "lowest_floor",
        "count_at_lowest", "second_price_manwon", "source", "read_at", "notes"]
XCOLS = ["date", "complex_id", "extra_key", "header_count", "lowest_ask_manwon", "lowest_dong", "lowest_type", "lowest_floor",
         "count_at_lowest", "second_price_manwon", "source", "read_at", "notes"]
PMIN, PMAX = 30000, 3000000      # 3억 ~ 300억(만원)
RATIO = 3.0                       # 직전 값·최근 실거래 대비 이 배수 밖이면 단위 오류 의심
KST = timezone(timedelta(hours=9))

def now_kst():
    return datetime.now(KST).replace(tzinfo=None)

def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def last_values(rows, key_fn):
    last = {}
    for r in sorted(rows, key=lambda r: (r["date"], r.get("read_at", ""))):
        if r.get("lowest_ask_manwon"):
            last[key_fn(r)] = (r["date"], int(r["lowest_ask_manwon"]))
    return last

def latest_deals():
    if not os.path.exists(DEALS_JSON):
        return {}
    out = {}
    for c in json.load(open(DEALS_JSON, encoding="utf-8"))["complexes"]:
        v = [d for d in c.get("deals", []) if not d[4]]
        if v:
            out[c["id"]] = (v[-1][0], v[-1][1])
    return out

def eok(m):
    return "%s억" % (("%.2f" % (m / 10000)).rstrip("0").rstrip("."))

def check_fields(tag, r, errs, warns, prev, deal, accept):
    hc = r.get("header_count")
    if not isinstance(hc, int) or isinstance(hc, bool) or hc < 0:
        errs.append("%s: header_count가 0 이상 정수가 아님(%r)" % (tag, hc)); return
    p = r.get("lowest_ask_manwon"); p2 = r.get("second_price_manwon"); k = r.get("count_at_lowest")
    if hc == 0:
        if p is not None:
            errs.append("%s: 매물 0건인데 최저가 %r" % (tag, p))
        return
    if not isinstance(p, int) or isinstance(p, bool):
        errs.append("%s: lowest_ask_manwon이 만원 정수가 아님(%r)" % (tag, p)); return
    if not (PMIN <= p <= PMAX):
        hint = " — 억 단위로 적은 듯(만원으로: 45억=450000)" if 3 <= p <= 300 else (" — 원 단위로 적은 듯" if p > PMAX * 1000 else "")
        errs.append("%s: 최저가 %d만원이 범위(3억~300억) 밖%s" % (tag, p, hint)); return
    if p2 is not None and (not isinstance(p2, int) or p2 < p):
        errs.append("%s: second_price_manwon(%r)이 최저가보다 작거나 정수가 아님" % (tag, p2))
    if p2 is not None and isinstance(p2, int) and p2 > p * RATIO:
        errs.append("%s: 두 번째 가격 %d이 최저가의 %.0f배 초과(단위 확인)" % (tag, p2, RATIO))
    if not isinstance(k, int) or k < 1 or k > hc:
        errs.append("%s: count_at_lowest(%r)는 1~header_count(%d) 정수여야 함" % (tag, k, hc))
    for f in ("lowest_dong", "lowest_type", "lowest_floor"):
        if r.get(f) is not None and not isinstance(r.get(f), str):
            errs.append("%s: %s는 문자열" % (tag, f))
    ok = accept
    for what, ref in (("직전 기록", prev), ("최근 실거래", deal)):
        if not ref:
            continue
        ratio = p / ref[1]
        if ratio > RATIO or ratio < 1 / RATIO:
            msg = "%s: 최저가 %s가 %s(%s %s)의 %.2f배 — 10배 단위 오류 의심" % (tag, eok(p), what, ref[0], eok(ref[1]), ratio)
            (warns if ok else errs).append(msg + (" [--accept-outlier로 허용]" if ok else " (화면 재확인 후 --accept-outlier)"))
        elif what == "직전 기록" and abs(ratio - 1) > 0.15:
            warns.append("%s: 직전 기록 대비 %+.1f%% (%s → %s) — 큰 변동, 화면 확인 권장" % (tag, (ratio - 1) * 100, eok(ref[1]), eok(p)))

def validate(day, targets, main_rows, extra_rows, accept=()):
    errs, warns = [], []
    date = day.get("date") if isinstance(day, dict) else None
    if not isinstance(date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        return ["date 형식(YYYY-MM-DD) 오류: %r" % (date,)], warns, None
    try:
        dd = datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        return ["없는 날짜: %s" % date], warns, None
    nk = now_kst()
    if dd.date() > nk.date():
        errs.append("미래 날짜 %s (지금 %s KST)" % (date, nk.strftime("%Y-%m-%d %H:%M")))
    reads = day.get("reads")
    if not isinstance(reads, list):
        return errs + ["reads가 목록이 아님"], warns, None
    tmap = {t["complex_id"]: t for t in targets["targets"]}
    seen = {}
    for i, r in enumerate(reads):
        cid = r.get("complex_id") if isinstance(r, dict) else None
        if cid not in tmap:
            errs.append("%d번째: 알 수 없는 complex_id %r" % (i + 1, cid)); continue
        if cid in seen:
            errs.append("%s: 같은 파일에 두 번" % cid); continue
        seen[cid] = r
    miss = [c for c in tmap if c not in seen]
    if miss:
        errs.append("%d개 단지 누락(%d/%d): %s" % (len(miss), len(seen), len(tmap), ", ".join(miss)))
    have = {(r["date"], r["complex_id"]) for r in main_rows}
    dup = [c for c in seen if (date, c) in have]
    if dup:
        errs.append("이미 %s에 기록된 단지 %d개(추가 전용): %s" % (date, len(dup), ", ".join(dup)))
    prev_main = last_values([r for r in main_rows if r["date"] < date], lambda r: r["complex_id"])
    prev_x = last_values([r for r in extra_rows if r["date"] < date], lambda r: (r["complex_id"], r["extra_key"]))
    deals = latest_deals()
    limit = nk + timedelta(minutes=10)
    for cid, r in seen.items():
        ra = r.get("read_at")
        m = re.fullmatch(r"(\d{4}-\d{2}-\d{2}) (\d{2}):(\d{2}) KST", ra or "")
        if not m:
            errs.append("%s: read_at 형식은 'YYYY-MM-DD HH:MM KST' (%r)" % (cid, ra))
        else:
            if m.group(1) != date:
                errs.append("%s: read_at 날짜 %s ≠ 파일 날짜 %s" % (cid, m.group(1), date))
            if datetime.strptime(ra[:16], "%Y-%m-%d %H:%M") > limit:
                errs.append("%s: read_at %s가 지금(%s KST)보다 늦음 — 실제 읽은 시각만 적기" % (cid, ra, nk.strftime("%H:%M")))
        check_fields(cid, r, errs, warns, prev_main.get(cid), deals.get(cid), cid in accept)
        xs = r.get("extras") or {}
        want = {x["key"] for x in tmap[cid].get("extra_reads", [])}
        for k in xs:
            if k not in want:
                errs.append("%s: 설정에 없는 extras 키 %r" % (cid, k))
        for k in want:
            if k not in xs:
                warns.append("%s: 참고 읽기 %s 없음(본 시리즈는 반영)" % (cid, k))
        for k, x in xs.items():
            if k in want:
                check_fields("%s/%s" % (cid, k), x, errs, warns, prev_x.get((cid, k)), None, cid in accept)
    return errs, warns, seen

def fmt(v):
    return "" if v is None else str(v)

def append_rows(path, cols, rows):
    old = ""
    if os.path.exists(path):
        old = open(path, encoding="utf-8-sig", newline="").read()
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    if not old.strip():
        w.writerow(cols)
    for r in rows:
        w.writerow([fmt(r.get(c)) for c in cols])
    if old and not old.endswith("\n"):
        old += "\n"
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        f.write(old + buf.getvalue())
    os.replace(tmp, path)

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("day_json")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--accept-outlier", action="append", default=[])
    a = ap.parse_args(argv)
    targets = json.load(open(TARGETS, encoding="utf-8"))
    try:
        day = json.load(open(a.day_json, encoding="utf-8"))
    except Exception as e:
        print("읽기 실패:", e); return 2
    main_rows, extra_rows = read_csv(CSV_MAIN), read_csv(CSV_EXTRA)
    errs, warns, seen = validate(day, targets, main_rows, extra_rows, set(a.accept_outlier))
    for w_ in warns:
        print("주의:", w_)
    if errs:
        print("거부: %d건 — 아무것도 쓰지 않았어요." % len(errs))
        for e in errs:
            print("  -", e)
        return 2
    date = day["date"]
    order = [t["complex_id"] for t in targets["targets"]]
    rows, xrows = [], []
    for cid in order:
        r = seen[cid]
        rows.append({**{c: r.get(c) for c in COLS if c not in ("date", "complex_id", "source")}, "date": date, "complex_id": cid, "source": SOURCE})
        for k, x in (r.get("extras") or {}).items():
            xrows.append({**{c: x.get(c) for c in XCOLS if c not in ("date", "complex_id", "extra_key", "source")},
                          "date": date, "complex_id": cid, "extra_key": k, "source": SOURCE, "read_at": x.get("read_at") or r.get("read_at")})
    print("검증 통과: %s · %d개 단지 · 참고 읽기 %d건" % (date, len(rows), len(xrows)))
    if a.dry_run:
        return 0
    append_rows(CSV_MAIN, COLS, rows)
    if xrows:
        append_rows(CSV_EXTRA, XCOLS, xrows)
    arch = os.path.join(DATA, "naver_daily", date + ".json")
    if os.path.abspath(a.day_json) != os.path.abspath(arch):
        os.makedirs(os.path.dirname(arch), exist_ok=True)
        json.dump(day, open(arch, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("추가 완료:", os.path.relpath(CSV_MAIN, HERE), "+%d" % len(rows), "|", os.path.relpath(CSV_EXTRA, HERE), "+%d" % len(xrows))
    if a.no_build:
        return 0
    sys.path.insert(0, HERE)
    import update_complexes as U
    rc = U.cmd_build(json.load(open(U.CFG, encoding="utf-8")))
    if rc not in (0,):
        print("빌드 실패(rc=%d) — CSV는 추가됐고 기존 complexes.html은 그대로예요." % rc); return 3
    man = {"date": date, "push_files": [
        {"path": "complexes.html", "box_path": os.path.join(HERE, "complexes.html")},
        {"path": "complexes-src/data/naver_asks_daily.csv", "box_path": CSV_MAIN},
        {"path": "complexes-src/data/naver_asks_daily_extra.csv", "box_path": CSV_EXTRA},
        {"path": "complexes-src/data/naver_daily/%s.json" % date, "box_path": arch}],
        "commit_message": "네이버 호가 %s (27개 단지)" % date}
    json.dump(man, open(os.path.join(DATA, "naver_push_manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("게시 목록: data/naver_push_manifest.json (push_files 1회, $file 4개)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
