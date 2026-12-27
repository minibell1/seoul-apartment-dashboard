#!/usr/bin/env python3
"""대표단지 실거래·호가 페이지 갱신 스크립트.

  python3 update_complexes.py            # = fetch + build (기본)
  python3 update_complexes.py fetch      # 국토부 실거래 수집만 (MOLIT_API_KEY 필요, 국내 네트워크 필요)
  python3 update_complexes.py build      # raw_molit/ + data/asking_prices.csv → data/complexes_data.json, complexes.html

실거래 수집 규칙
  - 2020-01 ~ 이번 달. 이미 받은 달은 건너뛰되, 최근 3개월(--refresh-recent)은 매번 다시 받아 늦은 신고·해제를 반영한다.
  - 월 파일은 전체 페이지 수신 + 건수 일치 시에만 교체(원자적). 실패한 달은 기존 파일을 그대로 쓴다 → 멱등.
  - 키(MOLIT_API_KEY 또는 --key-file)는 출력하지 않고 모든 로그에서 '***'로 가린다.
빌드 규칙
  - 설정(complexes_config.json)의 단지명(aptNm)·법정동·전용면적 범위로 거래를 고른다.
  - 해제 거래(cdealType='O')는 표시만 하고 중위값·고점·최근 거래·갭 계산에서 제외한다.
  - 새 산출물은 임시 파일로 만들어 검증한 뒤 교체한다. 검증 실패·예외 시 기존 data/·complexes.html을 그대로 둔다.
상태: data/complexes_status.json (status = UPDATED | NO_CHANGE | FAILED | PARTIAL)
"""
import argparse, base64, csv, glob, hashlib, io, json, os, re, statistics, sys, traceback
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
RAW = os.path.join(HERE, "raw_molit")
DATA = os.path.join(HERE, "data")
CFG = os.path.join(HERE, "complexes_config.json")
ASK = os.path.join(DATA, "asking_prices.csv")
OUT_JSON = os.path.join(DATA, "complexes_data.json")
OUT_HTML = os.path.join(HERE, "complexes.html")
STATUS = os.path.join(DATA, "complexes_status.json")
NAVER_CSV = os.path.join(DATA, "naver_asks_daily.csv")          # 네이버부동산 일일 최저 호가(추가 전용, ingest_naver.py)
NAVER_X_CSV = os.path.join(DATA, "naver_asks_daily_extra.csv")  # 참고용 다른 평형 읽기(본 시리즈와 섞지 않음)
NAVER59_CSV = os.path.join(DATA, "naver_asks_daily59.csv")      # 59㎡ 일일 최저 호가(ingest_naver.py --daily59)
NAVER59_CSV_LEGACY = os.path.join(DATA, "naver_weekly59.csv")  # 예전 이름, 새 파일이 없을 때만 읽음

NAVER_TGT = os.path.join(HERE, "naver_targets.json")
REDEV = os.path.join(HERE, "redev_status.json")        # 정비사업(재건축·리모델링) 진행 단지 표시(2026-12-11)
NAVER_RULE_FROM = "2026-12-05"   # 실거주 제외·이상 저가 규칙을 적용한 첫날
AREA59 = (55.0, 62.0)             # 59㎡ 보기에 쓰는 전용면적 범위(설정 area59로 덮어씀)

def exclusions_affect_lowest(p, excl):
    """규칙 변경일에 '기준 변경'으로 볼지: 제외 매물이 오늘 실거주 최저가를 바꿨는지.
    오늘 최저보다 싼 제외가가 있거나, 실거주 가능 매물이 하나도 없으면 True.
    이전 날 최저와 같거나 그보다 비싸기만 한 제외(오늘 최저보다 낮지 않음)는 해당 없음.
    """
    prices = []
    for e in excl or []:
        if not isinstance(e, dict):
            continue
        v = e.get("price_manwon")
        if v is None:
            v = e.get("p")
        if isinstance(v, int) and not isinstance(v, bool):
            prices.append(v)
    if p is None:
        return bool(prices)
    return any(ep < p for ep in prices)

TEMPLATE = os.path.join(HERE, "src", "template.html")
FONT_SRC = os.path.join(HERE, "..", "fonts", "PretendardVariable.woff2")
FONT_CACHE = os.path.join(HERE, "src", "font-subset.woff2")

ASK_COLS = ["date", "complex_id", "lowest_ask_manwon", "lowest_floor", "low_floor", "count_at_lowest",
            "count_at_lowest_is_min", "pyeong_listings", "total_listings", "source", "source_url", "note"]

def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")

def norm(s):
    s = re.sub(r"\([^)]*\)", "", s or "")  # 국토부 단지명의 괄호 동 표기 제거
    return re.sub(r"[\s,.·ㆍ()\-_]", "", s)

def atomic_write(path, text, mode="w"):
    tmp = path + ".tmp"
    with open(tmp, mode, **({"encoding": "utf-8"} if "b" not in mode else {})) as f:
        f.write(text)
    os.replace(tmp, path)

# ---------------- fetch ----------------
def cmd_fetch(a, cfg):
    import molit_fetch as mf
    mf._KEY = mf.load_key(a.key_file)
    if not mf._KEY:
        return {"ok": False, "error": "MOLIT_API_KEY 없음(환경변수 또는 --key-file)"}
    os.makedirs(RAW, exist_ok=True)
    lawds = sorted({c["lawd_cd"] for c in cfg["complexes"]})
    to = a.to or datetime.now().strftime("%Y%m")
    ms = list(mf.months(a.frm, to))
    recent = set(ms[-a.refresh_recent:]) if a.refresh_recent > 0 else set()
    jobs = [(l, ym) for l in lawds for ym in ms
            if a.full or ym in recent or not os.path.exists(os.path.join(RAW, "%s_%s.json" % (l, ym)))]
    from concurrent.futures import ThreadPoolExecutor, as_completed
    ok, fail = 0, []
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(mf.fetch_month, l, ym, RAW): (l, ym) for l, ym in jobs}
        for f in as_completed(futs):
            l, ym = futs[f]
            try:
                f.result(); ok += 1
            except Exception as e:
                fail.append([l, ym, mf.redact(e)])
    res = {"ok": not fail, "requested": len(jobs), "fetched": ok, "failed": fail[:50], "n_failed": len(fail),
           "range": [ms[0], ms[-1]], "at": now()}
    print(mf.redact(json.dumps({k: v for k, v in res.items() if k != "failed"}, ensure_ascii=False)))
    for x in fail[:5]:
        print("  실패:", mf.redact(x))
    return res

# ---------------- build ----------------
def parse_deal(it):
    try:
        y, m, d = int(it["dealYear"]), int(it["dealMonth"]), int(it["dealDay"])
        price = int(it["dealAmount"].replace(",", "").strip())
        area = float(it["excluUseAr"])
    except Exception:
        return None
    fl = it.get("floor", "").strip()
    try:
        fl = int(fl)
    except Exception:
        fl = None
    cancelled = it.get("cdealType", "").strip().upper() == "O"
    cd = it.get("cdealDay", "").strip()
    m2 = re.match(r"^(\d{2})\.(\d{1,2})\.(\d{1,2})$", cd)
    if m2:
        cd = "20%s-%02d-%02d" % (m2.group(1), int(m2.group(2)), int(m2.group(3)))
    return {"d": "%04d-%02d-%02d" % (y, m, d), "p": price, "f": fl, "a": round(area, 2), "x": 1 if cancelled else 0,
            "xd": cd if cancelled else "", "g": it.get("dealingGbn", "").strip(), "dong": it.get("aptDong", "").strip(),
            "n": it.get("aptNm", "").strip(), "r": it.get("rgstDate", "").strip()}

def load_raw():
    by_lawd, months_have, fetched = {}, {}, []
    for p in sorted(glob.glob(os.path.join(RAW, "*_*.json"))):
        b = os.path.basename(p)
        if b.startswith("_"):
            continue
        try:
            j = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        by_lawd.setdefault(j["lawd"], []).append(j)
        months_have.setdefault(j["lawd"], []).append(j["ym"])
        fetched.append(j.get("fetched_at", ""))
    return by_lawd, months_have, (max(fetched) if fetched else None)

def read_asking(path, known_ids):
    """전체 파일을 검증. 하나라도 잘못되면 예외(부분 반영 없음)."""
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp949"):
        try:
            txt = raw.decode(enc); break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("인코딩을 읽을 수 없음")
    rd = csv.DictReader(io.StringIO(txt))
    miss = [c for c in ("date", "complex_id", "lowest_ask_manwon") if c not in (rd.fieldnames or [])]
    if miss:
        raise ValueError("필수 열 없음: %s" % miss)
    out, errs, seen = [], [], set()
    for i, r in enumerate(rd, start=2):
        r = {k: (v or "").strip() for k, v in r.items() if k}
        if not any(r.values()):
            continue
        try:
            datetime.strptime(r["date"], "%Y-%m-%d")
        except Exception:
            errs.append("%d행 날짜 형식(YYYY-MM-DD) 오류" % i); continue
        if r["complex_id"] not in known_ids:
            errs.append("%d행 알 수 없는 complex_id %s" % (i, r["complex_id"])); continue
        def num(k, req=False):
            v = r.get(k, "").replace(",", "")
            if v == "":
                if req: raise ValueError(k)
                return None
            if not re.fullmatch(r"\d+", v): raise ValueError(k)
            return int(v)
        try:
            row = {"date": r["date"], "id": r["complex_id"], "ask": num("lowest_ask_manwon", True),
                   "floor": r.get("lowest_floor", ""), "low": r.get("low_floor", "").upper()[:1],
                   "cnt": num("count_at_lowest"), "cntmin": r.get("count_at_lowest_is_min", "").upper()[:1] == "Y",
                   "py": num("pyeong_listings"), "tot": num("total_listings"),
                   "src": r.get("source", ""), "url": r.get("source_url", ""), "note": r.get("note", "")}
        except ValueError as e:
            errs.append("%d행 숫자 오류(%s)" % (i, e)); continue
        if row["ask"] < 1000 or row["ask"] > 5000000:
            errs.append("%d행 호가 범위 이상(만원 단위인지 확인)" % i); continue
        key = (row["date"], row["id"])
        if key in seen:
            errs.append("%d행 같은 날짜·단지 중복" % i); continue
        seen.add(key); out.append(row)
    if errs:
        raise ValueError("; ".join(errs[:10]) + (" 외 %d건" % (len(errs) - 10) if len(errs) > 10 else ""))
    out.sort(key=lambda r: (r["id"], r["date"]))
    return out

LAG_DAYS = 30      # 신고기한(계약 후 30일)
SMALL_N = 5        # 표본 적음 기준(미만)

def complete_through(asof):
    """asof(YYYY-MM-DD) 기준으로 신고기한 30일이 모두 지난 마지막 계약월(YYYY-MM)."""
    from datetime import timedelta
    a = date(int(asof[:4]), int(asof[5:7]), int(asof[8:10]))
    y, m = a.year, a.month
    while True:
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        last = date(ny, nm, 1) - timedelta(days=1)
        if last + timedelta(days=LAG_DAYS) <= a:
            return "%04d-%02d" % (y, m)
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)

def ym_add(ym, k):
    y, m = int(ym[:4]), int(ym[5:7]) + k
    while m <= 0: y, m = y - 1, m + 12
    while m > 12: y, m = y + 1, m - 12
    return "%04d-%02d" % (y, m)

def dedup_valid(deals):
    """해제되지 않은 거래 중 계약일·금액·층·전용면적·단지명·동이 모두 같은 행은 하나만 남긴다.
    (국토부 API가 같은 달 응답 안에 같은 행을 두 번 이상 돌려주는 경우가 있음)"""
    seen, out, removed = set(), [], []
    for d in deals:
        if not d["x"]:
            k = (d["d"], d["p"], d["f"], d["a"], d["n"], d["dong"])
            if k in seen:
                removed.append(d); continue
            seen.add(k)
        out.append(d)
    return out, removed

def _int(v):
    v = (v or "").strip().replace(",", "")
    return int(v) if re.fullmatch(r"\d+", v) else None

def read_naver(known_ids, main_csv=None):
    """naver_asks_daily(.csv/_extra.csv) → {complex_id: [일별 행]}, {complex_id: {key: 최신 참고 행}}
    main_csv를 주면(59㎡ 주간 CSV) 그 파일만 읽고 참고 읽기는 없다."""
    def rows(path):
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    def _json(v, default):
        v = (v or "").strip()
        if not v:
            return default
        try:
            return json.loads(v)
        except Exception:
            raise ValueError("naver CSV JSON 칸을 해석할 수 없음: %s" % v[:80])
    def row(r, with_note):
        o = {"d": r["date"], "at": r.get("read_at", ""), "n": _int(r.get("header_count")), "p": _int(r.get("lowest_ask_manwon")),
             "dong": (r.get("lowest_dong") or "").strip(), "ty": (r.get("lowest_type") or "").strip(), "fl": (r.get("lowest_floor") or "").strip(),
             "k": _int(r.get("count_at_lowest")), "p2": _int(r.get("second_price_manwon") or r.get("next_price_manwon")),
             "p2dong": (r.get("second_dong") or r.get("next_dong") or "").strip(),
             "p2ty": (r.get("second_type") or r.get("next_type") or "").strip(),
             "p2fl": (r.get("second_floor") or r.get("next_floor") or "").strip()}
        raw_ex = (r.get("excluded_listings") or "").strip()
        raw_ab = (r.get("abnormal_low") or "").strip()
        o["rule"] = bool(raw_ex or raw_ab)   # 칸이 있으면(빈 목록 []·false 포함) 규칙 적용일
        ex = _json(raw_ex, None)
        o["excl"] = ex if isinstance(ex, list) else []
        ab = _json(raw_ab, None) if raw_ab not in ("false", "False") else False
        if ab is True:
            ab = {"flag": True, "price_manwon": o["p"], "dong": o["dong"], "ty": o["ty"], "fl": o["fl"]}
        if isinstance(ab, dict) and ab.get("flag"):
            o["abn"] = {"flag": True, "p": ab.get("price_manwon") or o["p"], "dong": (ab.get("dong") or o["dong"] or "").strip(),
                        "ty": (ab.get("type") or o["ty"] or "").strip(), "fl": (ab.get("floor") or o["fl"] or "").strip(),
                        "note": (ab.get("note") or "").strip()}
        else:
            o["abn"] = None
        # 근저당 설정 가능 매물(선택, 2026-12-14~): 실거주 최저 호가와 별도. 칸이 비면 키 자체를 만들지 않음.
        raw_mg = (r.get("seller_mortgage") or "").strip()
        if raw_mg and raw_mg not in ("null", "false", "{}"):
            mg = _json(raw_mg, None)
            if isinstance(mg, dict):
                o["mg"] = {"p": mg.get("price_manwon") if isinstance(mg.get("price_manwon"), int) else None,
                           "lim": (mg.get("loan_limit") or "금액 미기재(협의)").strip(), "note": (mg.get("note") or "").strip()}
        if with_note:
            o["note"] = (r.get("notes") or "").strip()
        return o
    main, extra = {}, {}
    seen = set()
    csvp = main_csv or NAVER_CSV
    for r in sorted(rows(csvp), key=lambda r: (r["date"], r["complex_id"])):
        cid = r["complex_id"]
        if cid not in known_ids or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["date"]):
            raise ValueError("%s: 잘못된 행 %s %s" % (os.path.basename(csvp), r.get("date"), cid))
        if (r["date"], cid) in seen:
            raise ValueError("%s: 같은 날짜·단지 중복 %s %s" % (os.path.basename(csvp), r["date"], cid))
        seen.add((r["date"], cid))
        main.setdefault(cid, []).append(r)
    out = {cid: [row(r, i == len(L) - 1) for i, r in enumerate(L)] for cid, L in main.items()}
    for L in out.values():
        prev = None
        for o in L:
            moved = prev is not None and o.get("p") != prev.get("p")
            # 규칙 적용 첫날이라도, 제외가 오늘 최저를 바꾸지 않았으면 실제 등락으로 본다(이후 규칙 변경일에도 동일).
            rule_start = bool(o.get("rule") and prev is not None and o["d"] >= NAVER_RULE_FROM and prev["d"] < NAVER_RULE_FROM)
            o["basis"] = bool(moved and rule_start and exclusions_affect_lowest(o.get("p"), o.get("excl")))
            prev = o
    tg = {t["complex_id"]: t for t in json.load(open(NAVER_TGT, encoding="utf-8"))["targets"]} if os.path.exists(NAVER_TGT) else {}
    for r in (sorted(rows(NAVER_X_CSV), key=lambda r: (r["date"], r["complex_id"])) if not main_csv else []):
        cid, k = r["complex_id"], r["extra_key"]
        lab = next((x["label"] for x in tg.get(cid, {}).get("extra_reads", []) if x["key"] == k), k)
        extra.setdefault(cid, {})[k] = dict(row(r, True), label=lab)
    return out, extra, tg


def make_series(raw_deals, done_ym):
    """한 평형대(84 또는 59)의 실거래 목록 → 화면용 묶음(deals·monthly·stats·parts). 중복 신고 제거 포함."""
    deals = sorted(raw_deals, key=lambda d: (d["d"], d["p"], d["f"] if d["f"] is not None else -99, d["dong"], d["x"]))
    deals, dups = dedup_valid(deals)
    valid = [d for d in deals if not d["x"]]
    months = {}
    for d in valid:
        months.setdefault(d["d"][:7], []).append(d["p"])
    med = [[m, int(round(statistics.median(v))), len(v)] for m, v in sorted(months.items())]
    latest = valid[-1] if valid else None
    cut = end = None
    if valid:
        end = min(latest["d"][:7], done_ym)
        cut = ym_add(end, -2)
    rec3 = [d["p"] for d in valid if cut and cut <= d["d"][:7] <= end]
    n24 = sum(1 for d in valid if d["d"] >= "2024-01-01")
    parts = []
    pn = {}
    for d in valid:
        pn.setdefault(norm(d["n"]), d["n"])
    if len(pn) > 1:
        for key in sorted(pn):
            nm = pn[key]
            v24 = [d for d in valid if norm(d["n"]) == key and d["d"] >= "2024-01-01"]
            parts.append([nm, len(v24), int(round(statistics.median([d["p"] for d in v24]))) if v24 else None,
                          v24[-1]["d"] if v24 else None, v24[-1]["p"] if v24 else None])
    out = {"deals": [[d["d"], d["p"], d["f"], d["a"], d["x"], d["xd"], d["g"], d["dong"], d["n"]] for d in deals],
           "monthly": med,
           "stats": {"n": len(valid), "n_cancel": len(deals) - len(valid),
                     "first": valid[0]["d"] if valid else None, "last": latest["d"] if latest else None,
                     "recent3_median": int(round(statistics.median(rec3))) if rec3 else None, "recent3_from": cut,
                     "recent3_to": end, "recent3_n": len(rec3), "n_since2024": n24, "n_dup": len(dups)},
           "parts": parts}
    return out, valid, deals, dups

def area_label59(sizes):
    v = sorted(a for a, _ in sizes)
    return "전용 %g㎡" % v[0] if v[0] == v[-1] else "전용 %g~%g㎡" % (v[0], v[-1])

def area59_of(c):
    """59 자리 전용면적 범위. 단지별 area59_min~area59_max가 있으면 그것(2026-12-24 래미안파인탑: 59 대신 64㎡대), 없으면 공통 AREA59."""
    if c.get("area59_min") is not None and c.get("area59_max") is not None:
        return (float(c["area59_min"]), float(c["area59_max"]))
    return AREA59

def build_s59(c, deals59, done_ym, nv59, nurl59):
    """59㎡ 보기용 묶음. 거래가 하나도 없으면 None(= '59 없음')."""
    if not deals59:
        return None, [], []
    ser, valid, alld, dups = make_series(deals59, done_ym)
    if not valid and not alld:
        return None, [], []
    cnt = {}
    for d in valid:
        cnt[d["a"]] = cnt.get(d["a"], 0) + 1
    sizes = sorted([a, n] for a, n in cnt.items()) or sorted([a, 0] for a in {d["a"] for d in alld})
    _a59 = area59_of(c)
    out = {"area": [_a59[0], _a59[1]], "sizes": sizes, "label": c.get("pyeong_label_59") or area_label59(sizes), "area_note": "", "naver_url": nurl59}
    out.update(ser); out["naver"] = nv59
    return out, valid, dups

def build_data(cfg):
    by_lawd, months_have, fetched_at = load_raw()
    # 원자료(raw_molit)가 통째로 없으면(박스 초기화 뒤 complexes-src에서 복구한 경우 등) 직전 빌드의 실거래를 그대로 쓴다.
    cache, prev_meta, prev_report = None, {}, {}
    if not by_lawd and os.path.exists(OUT_JSON):
        prev = json.load(open(OUT_JSON, encoding="utf-8"))
        cache = {c["id"]: c for c in prev["complexes"] if c.get("deals")}
        prev_meta = prev.get("meta", {})
        rp = os.path.join(DATA, "match_report.json")
        prev_report = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
        fetched_at = prev_meta.get("molit_fetched_at")
    asof = prev_meta.get("asof") if cache else (fetched_at or now())[:10]
    asof = asof or now()[:10]
    done_ym = complete_through(asof)
    global AREA59
    if cfg.get("area59"):
        AREA59 = (float(cfg["area59"][0]), float(cfg["area59"][1]))
    naver, naver_x, ntg = read_naver({c["id"] for c in cfg["complexes"]})
    nv59p = NAVER59_CSV if os.path.exists(NAVER59_CSV) else (NAVER59_CSV_LEGACY if (NAVER59_CSV==os.path.join(DATA,"naver_asks_daily59.csv") and os.path.exists(NAVER59_CSV_LEGACY)) else NAVER59_CSV)
    naver59, _x59, _t59 = read_naver({c["id"] for c in cfg["complexes"]}, nv59p)
    asking = read_asking(ASK, {c["id"] for c in cfg["complexes"]}) if os.path.exists(ASK) else []
    complexes, report = [], {}
    latest_any = None
    latest59 = None
    for c in cfg["complexes"]:
        nv = naver.get(c["id"], [])
        nurl = ntg.get(c["id"], {}).get("filtered_url") or c.get("naver_url")
        if cache and c["id"] in cache:
            pc = cache[c["id"]]
            lt = pc["stats"].get("last")
            if lt and (latest_any is None or lt > latest_any):
                latest_any = lt
            s59c = pc.get("s59")
            if s59c:
                s59c = dict(s59c, naver=naver59.get(c["id"], []), naver_url=ntg.get(c["id"], {}).get("filtered_url_59") or None)
            complexes.append(dict(pc, name=c["name"], region=c["region"], gu=c["gu"], label=c["pyeong_label"], note=c.get("note", ""),
                                  area_note=c.get("area_note", ""), suggested=bool(c.get("suggested")), naver_url=nurl,
                                  asking=[{k: v for k, v in r.items() if k != "id"} for r in asking if r["id"] == c["id"]],
                                  naver=nv, naver_extra=naver_x.get(c["id"], {}), s59=s59c))
            report[c["id"]] = prev_report.get(c["id"], {"name": c["name"], "from_cache": True})
            continue
        names = {norm(n) for n in c["apt_names"]}
        umd = c.get("umd", "").strip()
        files = by_lawd.get(c["lawd_cd"], [])
        deals, name_hist, area_hist, umd_names, deals59 = [], {}, {}, {}, []
        _a59 = area59_of(c)
        for j in files:
            for it in j["items"]:
                if umd and it.get("umdNm", "").strip() not in umd.split("·"):  # '·'로 여러 법정동 허용(한 단지가 법정동 두 곳에 걸칠 때: 과천 래미안슈르)
                    continue
                nm = it.get("aptNm", "").strip()
                umd_names[nm] = umd_names.get(nm, 0) + 1
                if norm(nm) not in names:
                    continue
                d = parse_deal(it)
                if not d:
                    continue
                k = "%s|%.0f" % (nm, d["a"])
                area_hist[k] = area_hist.get(k, 0) + 1
                if c["area_min"] <= d["a"] <= c["area_max"]:
                    deals.append(d); name_hist[nm] = name_hist.get(nm, 0) + 1
                elif _a59[0] <= d["a"] <= _a59[1]:
                    deals59.append(d)
        ser, valid, deals, dups = make_series(deals, done_ym)
        latest = valid[-1] if valid else None
        if latest and (latest_any is None or latest["d"] > latest_any):
            latest_any = latest["d"]
        peak = None
        for d in valid:
            if d["d"] >= "2024-01-01" and (peak is None or d["p"] > peak["p"]):
                peak = d
        s59, valid59, dups59 = build_s59(c, deals59, done_ym, naver59.get(c["id"], []), ntg.get(c["id"], {}).get("filtered_url_59") or None)
        if valid59 and (latest59 is None or valid59[-1]["d"] > latest59):
            latest59 = valid59[-1]["d"]
        ask = [r for r in asking if r["id"] == c["id"]]
        complexes.append({
            "id": c["id"], "name": c["name"], "region": c["region"], "gu": c["gu"], "umd": umd, "lawd": c["lawd_cd"],
            "label": c["pyeong_label"], "blog_label": c.get("blog_label", ""), "area": [c["area_min"], c["area_max"]],
            "area_verified": bool(c.get("area_verified")), "area_note": c.get("area_note", ""),
            "suggested": bool(c.get("suggested")), "note": c.get("note", ""), "naver_url": nurl,
            "deals": ser["deals"], "monthly": ser["monthly"], "stats": ser["stats"], "parts": ser["parts"],
            "asking": [{k: v for k, v in r.items() if k != "id"} for r in ask],
            "naver": nv, "naver_extra": naver_x.get(c["id"], {}), "s59": s59,
        })
        report[c["id"]] = {"name": c["name"], "matched": len(deals) + len(dups), "valid": len(valid),
                           "dup_removed": len(dups),
                           "dup_examples": [[d["d"], d["p"], d["f"], d["a"], d["dong"], d["n"]] for d in dups[:8]],
                           "names_matched": name_hist, "area_hist_all_bands": dict(sorted(area_hist.items())),
                           "umd_top_names": dict(sorted(umd_names.items(), key=lambda kv: -kv[1])[:25]) if not deals else {},
                           "s59": ({"sizes": s59["sizes"], "valid": s59["stats"]["n"], "cancelled": s59["stats"]["n_cancel"], "dup_removed": s59["stats"]["n_dup"],
                                    "last": s59["stats"]["last"]} if s59 else None)}
    # 네이버 호가 상태(최신 읽기 날짜 기준): read=그날 읽음(가격 있음) · zero=그날 읽었고 매물 0건 · excluded=그날 읽었고 전부 실거주 제외
    # url_pending=URL이 아직 없어(naver_pending) 읽지 않음 · unread=URL은 있는데 그날 읽지 않음. "매물 없음"은 zero일 때만.
    def nv_state(series, latest, tgt, size):
        pend = bool(tgt.get("naver_pending_59")) if size == 59 else bool(tgt.get("naver_pending"))
        url = tgt.get("filtered_url_59") if size == 59 else tgt.get("filtered_url")
        last = series[-1] if series else None
        if last and latest and last["d"] == latest:
            if last.get("n") == 0:
                return "zero"
            if last.get("p") is None and last.get("excl"):
                return "excluded"
            return "read"
        return "url_pending" if (pend or not url) else "unread"
    _last84 = max((r["d"] for L in naver.values() for r in L), default=None)
    _last59 = max((r["d"] for L in naver59.values() for r in L), default=None)
    for cx in complexes:
        cx["nv_state"] = nv_state(cx.get("naver") or [], _last84, ntg.get(cx["id"], {}), 84)
        # 2026-12-27: 매물이 계속 0건이라 읽기에서 뺀 슬롯(ask_off_84 / ask_off_59)은 페이지에서 호가를 표시하지 않음(실거래는 그대로).
        if ntg.get(cx["id"], {}).get("ask_off_84"):
            cx["ask_off"] = True
        else:
            cx.pop("ask_off", None)
        if cx.get("s59"):
            cx["s59"] = dict(cx["s59"], nv_state=nv_state(cx["s59"].get("naver") or [], _last59, ntg.get(cx["id"], {}), 59),
                             has59_target=bool(ntg.get(cx["id"], {}).get("has59")))
            if ntg.get(cx["id"], {}).get("ask_off_59"):
                cx["s59"]["ask_off"] = True
            else:
                cx["s59"].pop("ask_off", None)
    allm = sorted({m for v in months_have.values() for m in v})
    nall = [r for L in naver.values() for r in L]
    meta = {"built_at": now(), "asof": asof, "complete_through": done_ym, "lag_days": LAG_DAYS, "small_n": SMALL_N,
            "dup_rule": "해제되지 않은 거래 중 계약일·금액·층·전용면적·단지명·동이 모두 같은 행은 1건만 남김", "molit_fetched_at": fetched_at, "molit_months": [allm[0], allm[-1]] if allm else None,
            "molit_lawd_months": {k: len(v) for k, v in months_have.items()}, "latest_contract": latest_any,
            "asking_last": max((r["date"] for r in asking), default=None), "asking_rows": len(asking),
            "naver_last_read": max((r["at"] for r in nall if r["at"]), default=None),
            "naver_last_date": max((r["d"] for r in nall), default=None),
            "naver_first_date": min((r["d"] for r in nall), default=None),
            "naver_days": len({r["d"] for r in nall}), "naver_rows": len(nall),
            "naver_source": "네이버부동산(fin.land.naver.com) 단지 매물 목록 — 사람이 브라우저로 확인(매매·해당 평형·낮은 가격순, 2026-12-05부터 실거주 가능 최저 호가)",
            "naver_rule_from": NAVER_RULE_FROM,
            "area59": [AREA59[0], AREA59[1]],
            "latest_contract59": latest59 if not cache else prev_meta.get("latest_contract59"),
            "naver59_last_read": max((r["at"] for L in naver59.values() for r in L if r["at"]), default=None),
            "naver59_last_date": max((r["d"] for L in naver59.values() for r in L), default=None),
            "naver59_first_date": min((r["d"] for L in naver59.values() for r in L), default=None),
            "naver59_days": len({r["d"] for L in naver59.values() for r in L}),
            "naver59_rows": sum(len(L) for L in naver59.values()),
            "naver59_source": "네이버부동산(fin.land.naver.com) 단지 매물 목록 — 59㎡대, 사람이 브라우저로 매일 확인(매매·낮은 가격순, 실거주 가능 최저 호가). 실거래는 매주.",
            "molit_from_cache": bool(cache),
            "source_molit": "국토교통부 아파트 매매 실거래가 상세 자료(공공데이터포털 API 15126468)",
            "source_molit_url": "https://www.data.go.kr/data/15126468/openapi.do",
            "regions": cfg["regions"]}
    if cache:
        for k in ("molit_months", "molit_lawd_months"):
            meta[k] = prev_meta.get(k)
    # 정비사업 진행 단지(재건축·리모델링) 표시: redev_status.json의 단지 id만 붙임. 파일이 없으면 표시 없음.
    rd = {}
    if os.path.exists(REDEV):
        rd = json.load(open(REDEV, encoding="utf-8")).get("items", {})
    for c in complexes:
        if c["id"] in rd:
            c["redev"] = rd[c["id"]]
        else:
            c.pop("redev", None)
    return {"meta": meta, "complexes": complexes}, report

def validate(data):
    assert data["complexes"], "단지 없음"
    for c in data["complexes"]:
        for d in c["deals"]:
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", d[0]) and d[1] > 0
        ds = [a["date"] for a in c["asking"]]
        assert ds == sorted(ds) and len(ds) == len(set(ds)), c["id"]
        nd = [a["d"] for a in c.get("naver", [])]
        assert nd == sorted(nd) and len(nd) == len(set(nd)), c["id"]
        for a in c.get("naver", []):
            assert a["p"] is None or 30000 <= a["p"] <= 3000000, (c["id"], a)
            for e in a.get("excl") or []:
                assert 30000 <= e.get("price_manwon", e.get("p", 0)) <= 3000000, (c["id"], e)
            if a.get("p2") is not None:
                assert 30000 <= a["p2"] <= 3000000 and (a["p"] is None or a["p2"] >= a["p"]), (c["id"], a)

def validate59(data):
    for c in data["complexes"]:
        s = c.get("s59")
        if not s:
            continue
        for d in s["deals"]:
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", d[0]) and d[1] > 0, c["id"]
            _lo, _hi = (s.get("area") or AREA59)  # 단지별 59 자리 범위(s59.area)가 있으면 그 범위로 검사
            assert _lo <= d[3] <= _hi, (c["id"], d)
        nd = [a["d"] for a in s.get("naver", [])]
        assert nd == sorted(nd) and len(nd) == len(set(nd)), c["id"]
        for a in s.get("naver", []):
            assert a["p"] is None or 30000 <= a["p"] <= 3000000, (c["id"], a)
            for e in a.get("excl") or []:
                assert 30000 <= e.get("price_manwon", e.get("p", 0)) <= 3000000, (c["id"], e)
            if a.get("p2") is not None:
                assert 30000 <= a["p2"] <= 3000000 and (a["p"] is None or a["p2"] >= a["p"]), (c["id"], a)

def embed_font(text):
    try:
        from fontTools import subset
        from fontTools.ttLib import TTFont
        extra = "‘’“”·…–—•▲▼↑↓≥≤†×→←※％"
        chars = set(text) | set(chr(c) for c in range(0x20, 0x7F)) | set(extra)
        f = TTFont(FONT_SRC)
        opt = subset.Options(); opt.flavor = "woff2"; opt.layout_features = ["*"]; opt.notdef_outline = True
        sub = subset.Subsetter(opt); sub.populate(unicodes=[ord(ch) for ch in chars if ord(ch) >= 0x20]); sub.subset(f)
        buf = io.BytesIO(); f.flavor = "woff2"; f.save(buf); b = buf.getvalue()
        open(FONT_CACHE, "wb").write(b)
    except Exception as ex:
        if not os.path.exists(FONT_CACHE):
            print("글꼴 내장 생략:", ex); return ""
        b = open(FONT_CACHE, "rb").read()
    return ('@font-face{font-family:"Pretendard Variable";font-weight:45 920;font-style:normal;font-display:swap;'
            'src:url(data:font/woff2;base64,' + base64.b64encode(b).decode() + ') format("woff2");}')

def render_html(data):
    tpl = open(TEMPLATE, encoding="utf-8").read()
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    names = json.dumps([[c["name"], c["label"], c["region"], c["gu"], c["note"], c["area_note"]] +
                        [a.get("note", "") + a.get("floor", "") for a in c["asking"]] +
                        [a.get("dong", "") + a.get("ty", "") + a.get("fl", "") + a.get("note", "")
                         + "".join((e.get("reason") or "") + (e.get("dong") or "") + (e.get("type") or "") for e in (a.get("excl") or []))
                         + ((a.get("abn") or {}).get("note") or "") + ((a.get("mg") or {}).get("note") or "") + ((a.get("mg") or {}).get("lim") or "") for a in c.get("naver", [])] +
                        [x.get("label", "") + x.get("ty", "") + x.get("fl", "") + x.get("note", "") + ((x.get("mg") or {}).get("note") or "") + ((x.get("mg") or {}).get("lim") or "") for x in c.get("naver_extra", {}).values()] +
                        [(c.get("s59") or {}).get("label", "")] +
                        [(c.get("redev") or {}).get("type", "") + (c.get("redev") or {}).get("stage", "") + (c.get("redev") or {}).get("basis", "")] +
                        [a.get("dong", "") + a.get("ty", "") + a.get("fl", "") + a.get("note", "")
                         + "".join((e.get("reason") or "") + (e.get("dong") or "") + (e.get("type") or "") for e in (a.get("excl") or []))
                         + ((a.get("abn") or {}).get("note") or "") + ((a.get("mg") or {}).get("note") or "") + ((a.get("mg") or {}).get("lim") or "") for a in (c.get("s59") or {}).get("naver", [])]
                        for c in data["complexes"]], ensure_ascii=False)
    font = embed_font(tpl + names)
    return tpl.replace("/*__FONT__*/", font).replace("__DATA__", blob)

def cmd_build(cfg, fetch_res=None):
    prev = json.load(open(STATUS, encoding="utf-8")) if os.path.exists(STATUS) else {}
    try:
        data, report = build_data(cfg)
        validate(data); validate59(data)
        had = sum((prev.get("counts") or {}).values())
        now_n = sum(c["stats"]["n"] for c in data["complexes"])
        if had and now_n < had * 0.5:
            raise RuntimeError("실거래가 %d건 → %d건으로 줄어듦(원자료 누락 의심) — 기존 결과 유지" % (had, now_n))
        os.makedirs(DATA, exist_ok=True)
        blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        h = hashlib.sha256(json.dumps({"c": data["complexes"]}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
        html = render_html(data)
        atomic_write(OUT_JSON, blob)
        atomic_write(os.path.join(DATA, "match_report.json"), json.dumps(report, ensure_ascii=False, indent=1))
        atomic_write(OUT_HTML, html)
        changed = h != prev.get("data_hash")
        st = "UPDATED" if changed else "NO_CHANGE"
        if fetch_res is not None and not fetch_res.get("ok"):
            st = "PARTIAL" if fetch_res.get("fetched") else ("FAILED" if not changed else "PARTIAL")
        status = {"status": st, "at": now(), "data_hash": h, "meta": data["meta"],
                  "fetch": fetch_res, "counts": {c["id"]: c["stats"]["n"] for c in data["complexes"]}}
        atomic_write(STATUS, json.dumps(status, ensure_ascii=False, indent=1))
        print("빌드 완료:", st, "| 최신 계약일", data["meta"]["latest_contract"], "| 네이버 호가 기준", data["meta"].get("naver_last_read"), "| 블로그 호가 최근", data["meta"]["asking_last"])
        return 0 if st in ("UPDATED", "NO_CHANGE") else 1
    except Exception as e:
        traceback.print_exc()
        prev.update({"status": "FAILED", "at": now(), "error": str(e)[:500], "fetch": fetch_res})
        atomic_write(STATUS, json.dumps(prev, ensure_ascii=False, indent=1))
        print("빌드 실패 — 기존 data/·complexes.html 유지:", e)
        return 2

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", default="update", choices=["update", "fetch", "build"])
    ap.add_argument("--from", dest="frm", default="202001")
    ap.add_argument("--to")
    ap.add_argument("--refresh-recent", type=int, default=3)
    ap.add_argument("--full", action="store_true", help="모든 달 다시 받기")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--key-file")
    a = ap.parse_args()
    cfg = json.load(open(CFG, encoding="utf-8"))
    fr = None
    if a.cmd in ("update", "fetch"):
        try:
            fr = cmd_fetch(a, cfg)
        except Exception as e:
            fr = {"ok": False, "error": str(e)[:300], "fetched": 0}
            print("수집 실패 — 기존 raw 유지:", fr["error"])
        if a.cmd == "fetch":
            sys.exit(0 if fr.get("ok") else 1)
    sys.exit(cmd_build(cfg, fr))

if __name__ == "__main__":
    main()
