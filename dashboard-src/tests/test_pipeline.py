#!/usr/bin/env python3
"""파이프라인 검사(브라우저 없이 빠름, 약 1~2분). 실제 작업 폴더는 건드리지 않고 임시 사본에서 update.py를 돌린다.
  python3 tests/test_pipeline.py            # 전체
  python3 tests/test_pipeline.py integrity  # 자료 무결성만
검사: 자료 무결성 · 같은 입력 재실행 NO_CHANGE(멱등) · 새 주 UPDATED 후 재실행 NO_CHANGE · 공식 수정 수용 ·
      같은 기준 과거 주 누락 시 기존 값 유지 · 기준시점 변경(부분=거부, 전체=교체) · 실패 시 기존 파일 보존(검증/저장/과거 자료) ·
      금리 실패가 가격 갱신을 막지 않음 · 금리 일별 최신일만 바뀌면 NO_CHANGE · complexes 링크 유지"""
import json, os, sys, shutil, subprocess, tempfile, hashlib, datetime, re, copy
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
RES = []
def ok(name, cond, detail=""):
    RES.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)
def md5(p): return hashlib.md5(open(p, "rb").read()).hexdigest() if os.path.exists(p) else None
KEEP = ["Seoul_Apartment_Dashboard.html", "data/dashboard_data.json", "data/rates_data.json", "publish/index.html", "publish/README.md"]

def integrity(root=HERE):
    import update
    d = json.load(open(os.path.join(root, "data/dashboard_data.json"), encoding="utf-8"))
    r = json.load(open(os.path.join(root, "data/rates_data.json"), encoding="utf-8"))
    D = [datetime.date.fromisoformat(x) for x in d["dates"]]
    ok("주간 기준일: 월요일·오름차순·중복 없음", all(x.weekday() == 0 for x in D) and D == sorted(set(D)))
    ok("주간 시작 2012-05-07, 관측 수 = dates 길이", d["dates"][0] == "2012-05-07" and d["weekly"]["count"] == len(D), f"{d['dates'][0]}~{d['dates'][-1]} n={len(D)}")
    gaps = [b.isoformat() for a, b in zip(D, D[1:]) if (b - a).days != 7]
    ok("7일 간격이 아닌 구간은 알려진 결측 주만", set(g[0] for g in d["weekly"]["gaps"]) <= {"2017-09-25", "2025-01-20", "2025-09-29"} and len(gaps) == len(d["weekly"]["gaps"]), str(d["weekly"]["gaps"]))
    g = {}
    for x in d["regions"]: g[x["g"]] = g.get(x["g"], 0) + 1
    ok("지역 57개(서울 25·수도권 20·비교 7·지방 5)", len(d["regions"]) == 57 and g == {"bench": 7, "seoul": 25, "capital": 20, "local": 5}, str(g))
    R = update.decode(d); bad = 0; n = 0
    for k, v in R.items():
        prev = None
        for i, x in enumerate(v["idx"]):
            if x is None: prev = None; continue
            if prev is not None and v["pr"][i] is not None:
                n += 1
                if abs((x / v["idx"][prev] - 1) * 100 - v["pr"][i]) > 0.0052: bad += 1
            prev = i
    ok("공식 주간 증감률 = 지수 재계산(±0.0052%p, 내장 지수는 소수 넷째 자리)", n > 40000 and bad == 0, f"{n}건 중 불일치 {bad}")
    ok("서울 25개 구 평균가격(천원) 모두 있음", all(x["price"] for x in d["regions"] if x["g"] == "seoul"), d["monthly"]["month"])
    ch = hashlib.sha256(json.dumps({"d": d["dates"], "r": [(x["k"], x["f"], x["i"], x["p"], x["price"], x["pm"]) for x in d["regions"]]}, ensure_ascii=False).encode()).hexdigest()[:16]
    ok("가격 content_hash 재계산 일치", ch == d["content_hash"])
    ok("금리 4종·기준금리 결정일 계단", set(r["series"]) == {"base", "mortgage", "ktb3", "ktb5"} and len(r["series"]["base"].get("steps", [])) >= 20, f"월 {r['rates_last']} · 일별 {r.get('rates_daily_last')}")
    rh = hashlib.sha256(json.dumps(r["series"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    ok("금리 content_hash 재계산 일치", rh == r["content_hash"])
    for name in ("Seoul_Apartment_Dashboard.html", "publish/index.html"):
        p = os.path.join(root, name)
        if not os.path.exists(p): continue
        h = open(p, encoding="utf-8").read()
        emb = json.loads(re.search(r'<script id="dashboard-data" type="application/json">(.*?)</script>', h, re.S).group(1))
        remb = json.loads(re.search(r'<script id="rates-data" type="application/json">(.*?)</script>', h, re.S).group(1))
        ok(f"{name}: 내장 가격·금리 = data/*.json", emb == d and remb == r)
        ok(f"{name}: 대표단지 링크·.xlink CSS 유지", 'href="./complexes.html"' in h and ".xlink{" in h)
    ps = os.path.join(root, "publish/data/status.json")
    if os.path.exists(ps):
        s = json.load(open(ps, encoding="utf-8"))
        ok("publish/data/status.json 기준일·해시 = 자료", s["weekly_last"] == d["weekly"]["last"] and s["content_hash"] == d["content_hash"] and s.get("rates_last") == r["rates_last"])

def sandbox():
    t = tempfile.mkdtemp(prefix="dashtest_")
    for f in os.listdir(HERE):
        if f.endswith(".py"): shutil.copy2(os.path.join(HERE, f), t)
    for dname in ("src", "data", "fonts", "raw", "raw_rates", "publish"):
        shutil.copytree(os.path.join(HERE, dname), os.path.join(t, dname), ignore=shutil.ignore_patterns("archive", "*.tmp", "PretendardVariable.woff2"))
    shutil.copy2(os.path.join(HERE, "Seoul_Apartment_Dashboard.html"), t)
    return t

def run(t, *args, env=None):
    e = {**os.environ, **(env or {})}
    p = subprocess.run([sys.executable, os.path.join(t, "update.py"), *args], cwd=t, capture_output=True, text=True, env=e, timeout=600)
    st = json.load(open(os.path.join(t, "status.json"), encoding="utf-8"))
    pst = json.load(open(os.path.join(t, "publish/data/status.json"), encoding="utf-8"))
    return p.returncode, st, pst, p

def snap(t): return {k: md5(os.path.join(t, k)) for k in KEEP}

def raw_copy(t, name):
    d = os.path.join(t, name); shutil.copytree(os.path.join(t, "raw"), d); return d
def lw(d): return json.load(open(os.path.join(d, "weekly_raw.json"), encoding="utf-8"))
def sw(d, w): json.dump(w, open(os.path.join(d, "weekly_raw.json"), "w", encoding="utf-8"), ensure_ascii=False)

def add_week(w, factor=1.001):
    ps = sorted(w["dates"]); last = ps[-1]; np_ = str(int(last) + 1) if not last.startswith("20") or len(last) == 6 else last
    if np_[-2:] == "53": np_ = str(int(np_[:4]) + 1) + "01"
    nd = (datetime.date.fromisoformat(w["dates"][last]) + datetime.timedelta(days=7)).isoformat()
    w["dates"][np_] = nd; w["end_id"] = np_
    for k, r in w["regions"].items():
        v = build_rates_num(r["od"].get(last))
        if v is None: continue
        nv = v * factor; r["od"][np_] = repr(nv); r["pr"][np_] = f"{round((nv / v - 1) * 100 + 1e-12, 2):.2f}"
    return nd
def build_rates_num(v):
    import build_data; return build_data.num(v)

def pipeline():
    RR = ["--rates-raw", os.path.join(HERE, "raw_rates", "ecos_raw.json")]
    t = sandbox(); print("sandbox", t)
    # 1. 같은 입력 → NO_CHANGE, 파일 불변(두 번)
    s0 = snap(t)
    c, st, pst, _ = run(t, "--raw-dir", os.path.join(t, "raw"), *RR)
    ok("현재 원자료 재실행 → NO_CHANGE(코드 0)", c == 0 and st["status"] == "NO_CHANGE" and pst["status"] == "NO_CHANGE", st.get("note"))
    c, st, pst, _ = run(t, "--raw-dir", os.path.join(t, "raw"), *RR)
    ok("두 번째 재실행도 NO_CHANGE, 대시보드 파일 불변", st["status"] == "NO_CHANGE" and snap(t) == s0)
    # 2. 금리 일별 최신일만 늘어난 경우 → NO_CHANGE
    er = json.load(open(os.path.join(HERE, "raw_rates", "ecos_raw.json"), encoding="utf-8"))
    er2 = copy.deepcopy(er)
    if er2.get("daily_base"): er2["daily_base"]["daily_last"] = "2026-12-31"
    p2 = os.path.join(t, "ecos_dailyonly.json"); json.dump(er2, open(p2, "w", encoding="utf-8"), ensure_ascii=False)
    c, st, pst, _ = run(t, "--raw-dir", os.path.join(t, "raw"), "--rates-raw", p2)
    ok("기준금리 일별 최신일만 변경 → NO_CHANGE(재게시 안 함)", st["status"] == "NO_CHANGE" and st["rates"]["status"] in ("MINOR", "NO_CHANGE") and snap(t) == s0, st["rates"]["status"])
    # 3. 실패 시 기존 파일 보존: 깨진 원자료
    bad = raw_copy(t, "raw_bad"); open(os.path.join(bad, "weekly_raw.json"), "w").write("{broken")
    c, st, pst, _ = run(t, "--raw-dir", bad, *RR)
    ok("깨진 원자료 → FAILED(코드 3), 파일 불변", c == 3 and st["status"] == "FAILED" and pst["status"] == "FAILED" and snap(t) == s0, st.get("error", "")[:80])
    ok("FAILED여도 게시본 status.json의 기준일 필드는 그대로", pst["weekly_last"] == json.load(open(os.path.join(t, "data/dashboard_data.json")))["weekly"]["last"])
    # 4. 과거 자료(최신 주 빠짐) → FAILED
    old_raw = raw_copy(t, "raw_old"); w = lw(old_raw); lastp = sorted(w["dates"])[-1]; del w["dates"][lastp]
    for r in w["regions"].values(): r["od"].pop(lastp, None); r["pr"].pop(lastp, None)
    sw(old_raw, w)
    c, st, pst, _ = run(t, "--raw-dir", old_raw, *RR)
    ok("최신 주가 빠진 과거 원자료 → FAILED, 파일 불변", st["status"] == "FAILED" and snap(t) == s0, st.get("error", "")[:80])
    # 5. 기준시점 변경 + 부분 시계열 → FAILED(이어 붙이지 않음)
    rb = raw_copy(t, "raw_rebase_part"); w = lw(rb); m = json.load(open(os.path.join(rb, "meta_raw.json"), encoding="utf-8"))
    m[w["statbl"]]["rpstuiNm"] = "2027.01.04=100"; json.dump(m, open(os.path.join(rb, "meta_raw.json"), "w", encoding="utf-8"), ensure_ascii=False)
    ps = sorted(w["dates"]); cut = ps[:300]
    for p in cut: del w["dates"][p]
    for r in w["regions"].values():
        for p in cut: r["od"].pop(p, None); r["pr"].pop(p, None)
        for p in list(r["od"]):
            x = build_rates_num(r["od"][p])
            if x is not None: r["od"][p] = repr(x * 0.9)
    sw(rb, w)
    c, st, pst, _ = run(t, "--raw-dir", rb, *RR)
    ok("기준시점 변경 + 부분 시계열 → FAILED(서로 다른 기준 잇지 않음), 파일 불변", st["status"] == "FAILED" and "기준시점" in st.get("error", "") and snap(t) == s0, st.get("error", "")[:90])
    # 5b. 기준 이름은 같은데 값이 일괄 0.9배(재기준 의심) + 부분 → FAILED
    m[w["statbl"]]["rpstuiNm"] = json.load(open(os.path.join(t, "data/dashboard_data.json")))["weekly"]["base"]
    json.dump(m, open(os.path.join(rb, "meta_raw.json"), "w", encoding="utf-8"), ensure_ascii=False)
    c, st, pst, _ = run(t, "--raw-dir", rb, *RR)
    ok("기준 이름 같아도 값이 일괄 변동 + 부분 시계열 → FAILED", st["status"] == "FAILED" and "기준시점" in st.get("error", "") and snap(t) == s0)
    # 6. 같은 기준·과거 주 일부 누락 → 기존 값으로 채워 NO_CHANGE
    part = raw_copy(t, "raw_partial"); w = lw(part); ps = sorted(w["dates"]); cut = ps[:100]
    for p in cut: del w["dates"][p]
    for r in w["regions"].values():
        for p in cut: r["od"].pop(p, None); r["pr"].pop(p, None)
    sw(part, w)
    c, st, pst, _ = run(t, "--raw-dir", part, *RR)
    ok("같은 기준·앞 100주 누락 원자료 → 기존 값으로 채움 → NO_CHANGE", st["status"] == "NO_CHANGE" and snap(t) == s0, st["status"] + " " + st.get("error", "")[:80])
    # 7. 저장 단계 강제 실패 → FAILED(코드 4), 전부 되돌림
    nw = raw_copy(t, "raw_newweek"); w = lw(nw); newd = add_week(w); sw(nw, w)
    c, st, pst, _ = run(t, "--raw-dir", nw, *RR, "--no-browser-check", env={"DASH_TEST_FAIL_COMMIT_AT": "4"})
    ok("새 주 입력 + 저장 중 강제 실패 → FAILED(코드 4), 파일 전부 되돌림", c == 4 and st["status"] == "FAILED" and snap(t) == s0, st.get("stage"))
    # 8. 새 주 + 금리 실패 → UPDATED(가격), 금리 기존 유지
    rates_before = md5(os.path.join(t, "data/rates_data.json"))
    badr = os.path.join(t, "bad_rates.json"); open(badr, "w").write("{}")
    c, st, pst, _ = run(t, "--raw-dir", nw, "--rates-raw", badr)
    ok(f"새 주({newd}) + 금리 실패 → UPDATED, 금리 FAILED·기존 유지", c == 0 and st["status"] == "UPDATED" and st["weekly_last"] == newd and st["rates"]["status"] == "FAILED" and md5(os.path.join(t, "data/rates_data.json")) == rates_before, st.get("browser_check"))
    ok("UPDATED: publish/ 갱신(상태·기준일·링크)", pst["status"] == "UPDATED" and pst["weekly_last"] == newd and 'href="./complexes.html"' in open(os.path.join(t, "publish/index.html"), encoding="utf-8").read())
    ok("UPDATED: 이전 자료 보관본 생성", any(f.startswith("dashboard_data_") for f in os.listdir(os.path.join(t, "data/archive"))))
    integrity_ok = len(RES)
    integrity(t)
    # 9. 같은 새 입력 재실행 → NO_CHANGE
    s1 = snap(t)
    c, st, pst, _ = run(t, "--raw-dir", nw, *RR)
    ok("갱신 후 같은 입력 재실행 → NO_CHANGE, 파일 불변", st["status"] == "NO_CHANGE" and snap(t) == s1, st["status"])
    # 10. 공식 수정(과거 한 주 값 변경, 증감률 일관) → UPDATED, 수정 건수 기록
    rv = raw_copy(t, "raw_rev"); shutil.copy2(os.path.join(nw, "weekly_raw.json"), os.path.join(rv, "weekly_raw.json"))
    w = lw(rv); ps = sorted(w["dates"]); p = ps[-5]; pp, pn = ps[-6], ps[-4]
    r = w["regions"]["S_강남구"]; v = build_rates_num(r["od"][p]) * 1.0005; r["od"][p] = repr(v)
    r["pr"][p] = f"{round((v / build_rates_num(r['od'][pp]) - 1) * 100 + 1e-12, 2):.2f}"; r["pr"][pn] = f"{round((build_rates_num(r['od'][pn]) / v - 1) * 100 + 1e-12, 2):.2f}"
    sw(rv, w)
    c, st, pst, _ = run(t, "--raw-dir", rv, *RR, "--no-browser-check")
    ok("공식 수정 → UPDATED, 수정 건수 기록", st["status"] == "UPDATED" and st["merge"]["revised_points"] >= 1 and any("공식 값 수정" in x for x in st["summary"]), st.get("merge", {}).get("revised_points"))
    # 11. 기준시점 변경 + 전체 시계열 → UPDATED(전체 교체)
    fb = raw_copy(t, "raw_rebase_full"); shutil.copy2(os.path.join(rv, "weekly_raw.json"), os.path.join(fb, "weekly_raw.json"))
    w = lw(fb); m = json.load(open(os.path.join(fb, "meta_raw.json"), encoding="utf-8")); m[w["statbl"]]["rpstuiNm"] = "2027.01.04=100"
    json.dump(m, open(os.path.join(fb, "meta_raw.json"), "w", encoding="utf-8"), ensure_ascii=False)
    for r in w["regions"].values():
        for p in list(r["od"]):
            x = build_rates_num(r["od"][p])
            if x is not None: r["od"][p] = repr(x * 0.9)
    sw(fb, w)
    c, st, pst, _ = run(t, "--raw-dir", fb, *RR, "--no-browser-check")
    nd_ = json.load(open(os.path.join(t, "data/dashboard_data.json"), encoding="utf-8"))
    ok("기준시점 변경 + 전체 시계열 → UPDATED(전체 교체, 새 기준)", st["status"] == "UPDATED" and st["merge"]["base_changed"] and nd_["weekly"]["base"] == "2027.01.04=100", st["status"] + " " + st.get("error", "")[:80])
    shutil.rmtree(t, ignore_errors=True)

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("all", "integrity"): print("== 자료 무결성 (작업 폴더)"); integrity()
    if which in ("all", "pipeline"): print("== 파이프라인 (임시 사본)"); pipeline()
    print(f"TOTAL {len(RES)} FAIL {RES.count(False)}"); sys.exit(1 if False in RES else 0)
