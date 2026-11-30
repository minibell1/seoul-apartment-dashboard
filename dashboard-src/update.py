#!/usr/bin/env python3
"""주간 갱신 파이프라인: 수집 → 병합 → 검증 → 변경 감지 → 재생성 → 게시 묶음(publish/).

사용법
  python3 update.py --raw-dir /path/raw   # 종민님 Mac에서 rone_fetch.py로 받은 raw/*.json 사용 (루틴 기본)
  python3 update.py                       # 이 컴퓨터에서 R-ONE 직접 수집(R-ONE 접속 가능한 한국 망에서만)
  옵션: --rates-raw <ecos_raw.json|폴더>  이미 받은 금리 원자료 사용 / --skip-rates 금리 생략 / --force 변화 없어도 재생성
        --no-browser-check  생성 HTML의 헤드리스 로드 검사 생략

결과 (루틴은 publish/data/status.json 또는 status.json 의 "status" 를 읽는다 — 두 파일의 status는 같다)
  UPDATED   : 새 HTML·자료·publish/ 생성 → publish/ 를 저장소에 푸시(PUBLISHING.md)
  NO_CHANGE : 새 자료·공식 수정·금리 변화 없음 → 푸시·알림 안 함
  FAILED    : 수집/검증/저장 실패 → 기존 자료·HTML·publish/index.html 그대로. 사유는 error
  종료 코드 : 0 = UPDATED/NO_CHANGE, 2 = 수집 실패, 3 = 검증 실패, 4 = 저장 실패

원칙
  - R-ONE 원자료는 매번 전체 시계열이다. 같은 기준시점(base)이면 새 값이 기존 값을 덮어쓴다(공식 수정 수용),
    새 원자료에 없는 과거 주만 기존 값으로 채운다.
  - 기준시점이 다르면 절대 이어 붙이지 않는다: 새 원자료가 기존 기간 전체를 덮어야 하고, 아니면 FAILED.
  - 금리(ECOS) 실패는 가격 갱신을 막지 않는다(기존 금리 유지, status.rates 에 기록).
  - 상승기·동결 음영은 HTML(app.js risingBands)이 내장 금리 자료로 매번 다시 계산한다 → 금리 갱신 = 음영 재계산.
  - 모든 산출물은 임시 폴더에서 만들고 검증한 뒤 한꺼번에 교체한다. 교체 중 실패하면 백업으로 되돌린다.
"""
import argparse, datetime, json, os, re, shutil, sys, tempfile, traceback, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_data, build_html, build_rates, make_publish

KST = datetime.timezone(datetime.timedelta(hours=9))
DATA = os.path.join(HERE, "data", "dashboard_data.json")
VALID = os.path.join(HERE, "data", "dashboard_data_validation.txt")
HTML = os.path.join(HERE, "Seoul_Apartment_Dashboard.html")
STATUS = os.path.join(HERE, "status.json")
RATES = os.path.join(HERE, "data", "rates_data.json")
PUB = os.path.join(HERE, "publish")
PUB_STATUS = os.path.join(PUB, "data", "status.json")
REQUIRED_HTML_MARKERS = ['href="./complexes.html"', ".xlink{", 'id="dashboard-data"', 'id="rates-data"', "function risingBands"]

def now(): return datetime.datetime.now(KST).isoformat(timespec="seconds")

def _dump(obj, path, **kw):
    tmp = path + ".tmp"; os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(tmp, "w", encoding="utf-8") as f: json.dump(obj, f, ensure_ascii=False, **kw)
    os.replace(tmp, path)

def write_status(obj, publish_status=None):
    """루트 status.json 기록. publish/data/status.json 에도 같은 status를 남긴다(게시된 내용 필드는 건드리지 않음)."""
    obj["checked_at"] = now()
    _dump(obj, STATUS, indent=1)
    if publish_status is None:   # NO_CHANGE / FAILED: 기존 게시본 정보는 그대로, 실행 결과만 갱신
        try:
            ps = json.load(open(PUB_STATUS, encoding="utf-8")) if os.path.exists(PUB_STATUS) else {}
            for k in ("status", "stage", "error", "note", "summary", "last_run"): ps.pop(k, None)
            ps = {"status": obj["status"], "last_run": {k: obj[k] for k in ("status", "stage", "error", "note", "checked_at", "weekly_last", "monthly_month") if k in obj}, **ps}
            _dump(ps, PUB_STATUS, indent=1)
        except Exception as ex:
            print("publish/data/status.json 기록 실패:", ex, file=sys.stderr)
    print(json.dumps(obj, ensure_ascii=False, indent=1))

def decode(data):
    out = {}
    for r in data["regions"]:
        n = len(data["dates"]); idx = [None]*n; pr = [None]*n; last = 0
        a = r["i"].split(","); b = r["p"].split(",")
        for j, v in enumerate(a):
            if v != "": last += int(v); idx[r["f"]+j] = last/1e4
            if j < len(b) and b[j] != "": pr[r["f"]+j] = int(b[j])/100
        out[r["k"]] = {"n": r["n"], "g": r["g"], "idx": idx, "pr": pr, "price": r["price"], "pm": r["pm"]}
    return out

# ---------------------------------------------------------------- 병합
def _num(v): return build_data.num(v)

def merge_raw(raw_dir, old, work):
    """새 원자료(raw_dir)와 기존 자료(old)를 합쳐 build_data가 읽을 원자료 폴더를 돌려준다. 반환 (dir, info).
    - 기준시점이 같으면: 새 값 우선(공식 수정 수용), 새 원자료에 없는 과거 주만 기존 값으로 채움.
    - 기준시점이 다르면(이름이 바뀌었거나 겹치는 기간 지수가 일제히 달라짐): 이어 붙이지 않음. 새 원자료가 기존 기간을 모두 덮어야 함."""
    w = json.load(open(os.path.join(raw_dir, "weekly_raw.json"), encoding="utf-8"))
    meta = json.load(open(os.path.join(raw_dir, "meta_raw.json"), encoding="utf-8"))
    info = {"revised_points": 0, "new_dates": [], "filled_from_existing": [], "base_changed": False}
    if not old: return raw_dir, info
    new_base = meta.get(w["statbl"], {}).get("rpstuiNm"); old_base = old["weekly"].get("base")
    iso_of = w["dates"]; p_of = {v: k for k, v in iso_of.items()}
    O = decode(old); od = old["dates"]
    newkeys = set(w["regions"]); miss_reg = [O[k]["n"] for k in O if k not in newkeys]
    if miss_reg: raise RuntimeError("새 원자료에 기존 지역이 없음: " + ", ".join(miss_reg))
    # 겹치는 기간 비교(공식 수정 건수, 기준 개편 감지)
    diffs = []; revised = 0
    for k, o in O.items():
        wr = w["regions"][k]
        for j, d in enumerate(od):
            p = p_of.get(d)
            if p is None: continue
            a, b = _num(wr["od"].get(p)), o["idx"][j]
            if a is None or b is None:
                if (a is None) != (b is None): revised += 1
                continue
            rel = abs(a / b - 1)
            diffs.append(rel)
            if abs(a - b) > 0.00006: revised += 1
    diffs.sort()
    shifted = bool(diffs) and len(diffs) >= 50 and diffs[len(diffs)//2] > 0.002   # 겹치는 값의 절반 이상이 0.2% 넘게 다름 → 재기준
    info["revised_points"] = revised
    info["base_changed"] = (new_base != old_base) or shifted
    info["new_base"] = new_base; info["old_base"] = old_base
    new_iso = set(iso_of.values()); info["new_dates"] = sorted(d for d in new_iso if d not in set(od))
    missing = [d for d in od if d not in new_iso]
    if new_iso and od and max(new_iso) < od[-1]:
        raise RuntimeError(f"수집 자료의 최신 기준일({max(new_iso)})이 기존({od[-1]})보다 이전 — 오래된 원자료로 보여 반영하지 않음")
    if info["base_changed"]:
        if missing:
            raise RuntimeError(f"지수 기준시점 변경({old_base} → {new_base}{', 값 일괄 변동' if shifted else ''})인데 새 원자료가 기존 기간 {len(missing)}주를 덮지 않음 "
                               f"(예: {missing[:3]}). 서로 다른 기준시점은 이어 붙이지 않습니다 — 전체 시계열을 다시 받으세요.")
        return raw_dir, info
    if not missing: return raw_dir, info
    # 같은 기준: 새 원자료에 없는 과거 주를 기존 값으로 채운 원자료를 만든다(기간 키 = ISO 날짜, 정렬 = 시간순)
    info["filled_from_existing"] = missing
    oi = {d: j for j, d in enumerate(od)}
    w2 = {**w, "dates": {}, "regions": {}, "filled_dates": missing}
    all_iso = sorted(new_iso | set(missing))
    for d in all_iso: w2["dates"][d] = d
    for k, wr in w["regions"].items():
        r2 = {**wr, "od": {}, "pr": {}}
        for d in all_iso:
            p = p_of.get(d)
            if p is not None:
                if p in wr["od"]: r2["od"][d] = wr["od"][p]
                if p in wr["pr"]: r2["pr"][d] = wr["pr"][p]
            elif k in O:
                j = oi[d]; v = O[k]["idx"][j]; q = O[k]["pr"][j]
                if v is not None: r2["od"][d] = repr(v)
                if q is not None: r2["pr"][d] = f"{q:.2f}"
        w2["regions"][k] = r2
    out = os.path.join(work, "merged_raw"); os.makedirs(out, exist_ok=True)
    _dump(w2, os.path.join(out, "weekly_raw.json"))
    for f in ("monthly_raw.json", "meta_raw.json"): shutil.copy2(os.path.join(raw_dir, f), os.path.join(out, f))
    return out, info

# ---------------------------------------------------------------- 요약
def summarize(old, new, minfo):
    nd = new["dates"]; R = decode(new); lines = []
    e = len(nd)-1
    def pct(v): return "–" if v is None else f"{v:+.2f}%"
    s = R["SEOUL"]; c = R["CAP"]
    lines.append(f"주간 기준일 {nd[-1]} (공표일정상 발표 {new['weekly']['scheduled_release']}) · 서울 {pct(s['pr'][e])} · 수도권 {pct(c['pr'][e])} · 전국 {pct(R['KR']['pr'][e])}")
    movers = sorted([(v["pr"][e], v["n"]) for k, v in R.items() if v["g"] != "bench" and v["pr"][e] is not None])
    if movers:
        lines.append("주간 상승률 상위: " + ", ".join(f"{n} {pct(x)}" for x, n in movers[::-1][:3]) + " / 하위: " + ", ".join(f"{n} {pct(x)}" for x, n in movers[:3]))
    up = sum(1 for v in R.values() if (v["pr"][e] or 0) > 0); dn = sum(1 for v in R.values() if (v["pr"][e] or 0) < 0)
    lines.append(f"상승 {up}개 · 하락 {dn}개 지역 (전체 {len(R)}개)")
    if old:
        if old["monthly"]["month"] != new["monthly"]["month"]:
            lines.append(f"월간 평균매매가격 기준월 갱신: {old['monthly']['month_label']} → {new['monthly']['month_label']} (서울 구 정렬 기준 변경)")
        if minfo.get("new_dates"): lines.append(f"새 주간 관측 {len(minfo['new_dates'])}개: {', '.join(minfo['new_dates'][-3:])}")
        if minfo.get("revised_points"): lines.append(f"기존 기간 공식 값 수정 {minfo['revised_points']}건 반영")
        if minfo.get("filled_from_existing"): lines.append(f"새 원자료에 없던 과거 {len(minfo['filled_from_existing'])}주는 기존 값 유지(같은 기준시점)")
        if minfo.get("base_changed"): lines.append(f"지수 기준시점 변경: {minfo.get('old_base')} → {minfo.get('new_base')} (전체 시계열 교체, 이어 붙이지 않음)")
    return lines

# ---------------------------------------------------------------- 금리
def material_hash(r):
    """금리 값·결정일 계단만으로 만든 해시. 기준금리 일별 최신일(daily_last)만 하루하루 늘어난 것은 '실질 변화'가 아님
    → 그것만으로는 UPDATED(재게시)하지 않고, 가격이 갱신될 때 함께 반영한다."""
    ser = {k: {f: v for f, v in s.items() if f not in ("daily_last", "daily_first")} for k, s in r["series"].items()}
    return hashlib.sha256(json.dumps(ser, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]

def refresh_rates(work, rates_raw=None, skip=False):
    """금리(ECOS) 갱신을 임시 폴더에 준비만 한다(교체는 commit 단계). 어떤 실패도 예외로 올리지 않는다.
    반환: (info, staged_path 또는 None).  일부 항목만 실패하면 그 항목은 기존 값 유지. 새 최신월이 기존보다 이전이면 거부."""
    old = json.load(open(RATES, encoding="utf-8")) if os.path.exists(RATES) else None
    info = {"previous_rates_last": old and old.get("rates_last")}
    if skip: return {**info, "status": "SKIPPED", "rates_last": info["previous_rates_last"], "note": "금리 갱신 생략(--skip-rates)"}, None
    try:
        raw = rates_raw
        if not raw:
            import ecos_fetch; raw = os.path.join(work, "rates_raw"); ecos_fetch.main(raw)
        rawfile = os.path.join(raw, "ecos_raw.json") if os.path.isdir(raw) else raw
        newp = os.path.join(work, "rates_data.json"); new = build_rates.build(rawfile, newp)
        if old:
            for sid, ser in old["series"].items():
                if sid not in new["series"]:
                    new["series"][sid] = ser; new["errors"][sid] = new["errors"].get(sid, "이번 수집에서 누락 — 기존 값 유지")
                elif new["series"][sid]["last"] < ser["last"]:
                    raise ValueError(f"{sid}: 새 자료의 최신월({new['series'][sid]['last']})이 기존({ser['last']})보다 이전")
                elif ser.get("steps") and not new["series"][sid].get("steps"):   # 일별 결정일 수집만 실패 → 기존 계단 유지
                    for k in ("steps", "daily_first", "daily_last"):
                        if k in ser: new["series"][sid][k] = ser[k]
                    new["errors"]["base_daily"] = new["errors"].get("base_daily", "일별 결정일 누락 — 기존 계단 유지")
            new["rates_last"] = max(x["last"] for x in new["series"].values())
            if new["series"].get("base", {}).get("daily_last"): new["rates_daily_last"] = new["series"]["base"]["daily_last"]
            new["content_hash"] = hashlib.sha256(json.dumps(new["series"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
            _dump(new, newp, separators=(",", ":"))
        changed = not (old and old.get("content_hash") == new["content_hash"])
        material = not (old and material_hash(old) == material_hash(new))
        return {**info, "status": "UPDATED" if material else ("MINOR" if changed else "NO_CHANGE"), "material": material, "rates_last": new["rates_last"], "rates_daily_last": new.get("rates_daily_last"),
                "fetched_at": new["fetched_at"], "errors": new["errors"], "note": "금리 기준월은 가격 통계 기준일과 별도"}, (newp if changed else None)
    except Exception as ex:
        return {**info, "status": "FAILED", "rates_last": info["previous_rates_last"], "error": str(ex)[:300], "note": "금리는 기존 자료 유지, 가격 갱신에는 영향 없음"}, None

# ---------------------------------------------------------------- 생성물 검증
def launch_browser(p):
    """Playwright 내장 크로미움 → 없으면 시스템 Chrome(/usr/bin/google-chrome). 박스 교체로 ~/.cache 가 지워져도 동작."""
    try: return p.chromium.launch()
    except Exception:
        for exe in (os.environ.get("CHROME_PATH"), "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"):
            if exe and os.path.exists(exe): return p.chromium.launch(executable_path=exe)
        raise

def check_html(path, data_path, rates_path, browser=True):
    h = open(path, encoding="utf-8").read()
    if len(h) < 100000: raise RuntimeError("생성된 HTML 크기가 비정상적으로 작음")
    for mk in REQUIRED_HTML_MARKERS:
        if mk not in h: raise RuntimeError(f"생성된 HTML에 필수 요소 없음: {mk}")
    d = json.loads(re.search(r'<script id="dashboard-data" type="application/json">(.*?)</script>', h, re.S).group(1))
    if d != json.load(open(data_path, encoding="utf-8")): raise RuntimeError("HTML 내장 가격 자료가 생성 자료와 다름")
    r = json.loads(re.search(r'<script id="rates-data" type="application/json">(.*?)</script>', h, re.S).group(1))
    if os.path.exists(rates_path) and r != json.load(open(rates_path, encoding="utf-8")): raise RuntimeError("HTML 내장 금리 자료가 생성 자료와 다름")
    if not browser: return "skipped"
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return "skipped (playwright 없음)"
    with sync_playwright() as p:
        try: b = launch_browser(p)
        except Exception as ex: return f"skipped (브라우저 실행 불가: {str(ex).splitlines()[0][:120]})"
        errs = []
        try:
            for vp in ({"width": 1440, "height": 1000}, {"width": 390, "height": 844}):
                ctx = b.new_context(viewport=vp, locale="ko-KR", timezone_id="Asia/Seoul")
                ctx.route("**/*", lambda rt: rt.abort() if not rt.request.url.startswith("file:") else rt.continue_())
                pg = ctx.new_page()
                pg.on("pageerror", lambda e: errs.append(str(e)))
                pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                pg.goto("file://" + path); pg.wait_for_timeout(700)
                n = pg.evaluate("document.querySelectorAll('#chart svg path, #chart canvas, #chart svg').length")
                if not n: errs.append(f"{vp['width']}px: 메인 차트가 그려지지 않음")
                ctx.close()
        finally:
            b.close()
    if errs: raise RuntimeError("생성된 HTML 브라우저 검사 실패: " + "; ".join(errs[:3]))
    return "ok (1440px, 390px, 콘솔 오류 0)"

# ---------------------------------------------------------------- 교체(원자적, 실패 시 되돌림)
def commit(pairs, work):
    """pairs: [(staged_path, target_path)]. 기존 대상은 백업 후 교체, 도중 실패 시 전부 되돌린다."""
    bdir = os.path.join(work, "backup"); os.makedirs(bdir, exist_ok=True); done = []
    try:
        for i, (src, dst) in enumerate(pairs):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            bk = os.path.join(bdir, f"{i}") if os.path.exists(dst) else None
            if bk: shutil.copy2(dst, bk)
            done.append((dst, bk))
            if os.environ.get("DASH_TEST_FAIL_COMMIT_AT") == str(i): raise OSError("테스트용 강제 실패")
            tmp = dst + ".new"; shutil.copy2(src, tmp); os.replace(tmp, dst)
    except Exception:
        for dst, bk in reversed(done):
            try:
                if bk: shutil.copy2(bk, dst + ".rb"); os.replace(dst + ".rb", dst)
                elif os.path.exists(dst): os.remove(dst)
            except Exception: pass
        raise

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--raw-dir"); ap.add_argument("--force", action="store_true")
    ap.add_argument("--rates-raw", help="이미 받은 ecos_raw.json(또는 폴더) 사용"); ap.add_argument("--skip-rates", action="store_true")
    ap.add_argument("--no-browser-check", action="store_true")
    a = ap.parse_args()
    old = json.load(open(DATA, encoding="utf-8")) if os.path.exists(DATA) else None
    base = {"previous_weekly_last": old and old["weekly"]["last"], "previous_monthly_month": old and old["monthly"]["month"]}
    work = tempfile.mkdtemp(prefix="rone_")
    raw = a.raw_dir
    if not raw:
        raw = os.path.join(work, "raw")
        try:
            import rone_fetch; rone_fetch.main(raw)
        except Exception as ex:
            write_status({**base, "status": "FAILED", "stage": "fetch", "error": str(ex)[:500], "note": "기존 자료와 대시보드 파일은 그대로입니다."}); return 2
    try:
        for f in ("weekly_raw.json", "monthly_raw.json", "meta_raw.json"):
            if not os.path.exists(os.path.join(raw, f)): raise RuntimeError(f"원자료 파일 없음: {f}")
        merged, minfo = merge_raw(raw, old, work)
        newpath = os.path.join(work, "dashboard_data.json")
        new, rep = build_data.build(merged, newpath)
        if old and new["weekly"]["last"] < old["weekly"]["last"]:
            raise RuntimeError(f"수집 자료의 최신 기준일({new['weekly']['last']})이 기존({old['weekly']['last']})보다 이전")
        if old and new["monthly"]["month"] < old["monthly"]["month"]:
            raise RuntimeError(f"월간 평균가격 기준월({new['monthly']['month']})이 기존({old['monthly']['month']})보다 이전")
        if old and new["weekly"]["count"] < old["weekly"]["count"] and not minfo.get("base_changed"):
            raise RuntimeError(f"주간 관측 수 감소 {old['weekly']['count']} → {new['weekly']['count']}")
    except Exception as ex:
        write_status({**base, "status": "FAILED", "stage": "validate", "error": str(ex)[:500], "note": "기존 자료와 대시보드 파일은 그대로입니다."}); return 3
    rinfo, rstaged = refresh_rates(work, a.rates_raw, a.skip_rates)
    price_same = bool(old and old.get("content_hash") == new["content_hash"])
    if price_same and not rinfo.get("material") and not a.force:
        write_status({**base, "status": "NO_CHANGE", "weekly_last": new["weekly"]["last"], "monthly_month": new["monthly"]["month"], "rates": rinfo,
                      "note": "새 자료·공식 수정 없음 — 게시·알림 불필요" + (" (금리 수집 실패: 기존 금리 유지)" if rinfo["status"] == "FAILED" else "")})
        shutil.rmtree(work, ignore_errors=True); return 0
    stage = "build"
    try:
        lines = summarize(old, new, minfo) if not price_same else ["가격 통계는 변동 없음" + (" — 금리(ECOS)만 갱신" if rinfo.get("material") else " (재생성 --force)")]
        if rinfo["status"] == "UPDATED": lines.append(f"금리(ECOS) 기준월 {rinfo.get('previous_rates_last')} → {rinfo['rates_last']}" if rinfo.get("previous_rates_last") != rinfo["rates_last"] else f"금리(ECOS) 값 갱신(기준월 {rinfo['rates_last']}, 기준금리 일별 {rinfo.get('rates_daily_last')})")
        if rinfo["status"] == "MINOR" and rstaged: lines.append(f"기준금리 일별 자료 최신일 {rinfo.get('rates_daily_last')}까지 반영(금리 변동 없음)")
        if rinfo["status"] == "FAILED": lines.append("금리 수집 실패 — 기존 금리 유지: " + rinfo.get("error", ""))
        # 1) 새 자료로 쓸 가격(새로 바뀐 경우만)·금리 파일 결정
        data_src = newpath if not price_same else DATA
        rates_src = rstaged or RATES
        # 2) HTML 생성·검증
        tmp_html = os.path.join(work, "dash.html"); build_html.build(data_src, tmp_html, rates_src)
        browser = check_html(tmp_html, data_src, rates_src, browser=not a.no_browser_check)
        # 3) 게시 묶음 생성(임시)
        rd = json.load(open(rates_src, encoding="utf-8")) if os.path.exists(rates_src) else {}
        ver_name = f"Seoul_Apartment_Dashboard_{new['weekly']['last']}_m{new['monthly']['month']}_r{(rd.get('rates_last') or 'none').replace('-','')}_d{(rd.get('rates_daily_last') or 'none').replace('-','')}.html"
        result = {**base, "status": "UPDATED", "weekly_last": new["weekly"]["last"], "weekly_count": new["weekly"]["count"],
                  "scheduled_release": new["weekly"]["scheduled_release"], "monthly_month": new["monthly"]["month"],
                  "fetched_at": new["fetched_at"], "summary": lines, "rates": rinfo, "price_changed": not price_same,
                  "merge": {k: (v if not isinstance(v, list) else v[-5:]) for k, v in minfo.items()}, "browser_check": browser}
        pub_tmp = os.path.join(work, "publish"); man = make_publish.build(pub_tmp, data_src, rates_src, tmp_html,
                                                                          extra={"status": "UPDATED", "summary": lines, "checked_at": now()})
        # 4) 교체
        stage = "save"
        pairs = []
        if not price_same:
            pairs += [(newpath, DATA), (os.path.join(work, "dashboard_data_validation.txt"), VALID)]
            if old: pairs.append((DATA, os.path.join(HERE, "data", "archive", f"dashboard_data_{old['weekly']['last']}_{old['monthly']['month']}_{old['content_hash']}.json")))
        if rstaged:
            pairs.append((rstaged, RATES))
            if os.path.exists(RATES):
                o = json.load(open(RATES, encoding="utf-8")); pairs.append((RATES, os.path.join(HERE, "data", "archive", f"rates_data_{o.get('rates_daily_last') or o.get('rates_last')}_{o.get('content_hash')}.json")))
        # 보관본은 덮어쓰기 전에 복사돼야 하므로 앞으로
        pairs.sort(key=lambda x: 0 if "archive" in x[1] else 1)
        pairs += [(tmp_html, HTML), (tmp_html, os.path.join(HERE, "versions", ver_name))]
        for f in ("index.html", "README.md", "PUBLISH.json", os.path.join("data", "status.json")):
            pairs.append((os.path.join(pub_tmp, f), os.path.join(PUB, f)))
        commit(pairs, work)
        result.update({"html": HTML, "version_file": os.path.join(HERE, "versions", ver_name),
                       "publish": {**man, "dir": PUB, "how": "PUBLISHING.md: push_files(owner,repo,branch,message,files=[index.html,README.md,data/status.json])"}})
    except Exception as ex:
        write_status({**base, "status": "FAILED", "stage": stage, "error": str(ex)[:500], "trace": traceback.format_exc()[-800:],
                      "note": "기존 자료·HTML·publish/ 그대로입니다."}); return 4 if stage == "save" else 3
    write_status(result, publish_status=True)
    shutil.rmtree(work, ignore_errors=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
