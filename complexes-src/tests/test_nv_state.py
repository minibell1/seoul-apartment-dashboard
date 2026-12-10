"""빌드가 넣는 네이버 호가 상태(nv_state) 검사: 임시 폴더에서만. 매물 0건 읽음(zero)과 읽지 않음(unread/url_pending)을 구분, 84·59."""
import copy, csv, json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import update_complexes as U
ok = []
def check(n, c, extra=""): ok.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + (" " + str(extra) if extra else ""))
tmp = tempfile.mkdtemp(prefix="nvstate_")
try:
    os.makedirs(os.path.join(tmp, "data"))
    for f in ("naver_asks_daily.csv", "naver_asks_daily59.csv", "naver_asks_daily_extra.csv", "asking_prices.csv"):
        shutil.copy(os.path.join(ROOT, "data", f), os.path.join(tmp, "data", f))
    T = json.load(open(os.path.join(ROOT, "naver_targets.json"), encoding="utf-8"))
    def wcsv(path, drop):
        rows = list(csv.DictReader(open(path, encoding="utf-8-sig"))); cols = list(rows[0].keys())
        rows = [r for r in rows if not (r["date"] == "2026-12-10" and r["complex_id"] in drop)]
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
    # 시나리오: 12-10에 bp_onebailey 84·59 읽기 없음(URL은 있음) / js_els 84·59 읽기 없음 + URL 없음(pending)
    wcsv(os.path.join(tmp, "data", "naver_asks_daily.csv"), {"bp_onebailey", "js_els"})
    wcsv(os.path.join(tmp, "data", "naver_asks_daily59.csv"), {"bp_onebailey", "js_els"})
    for t in T["targets"]:
        if t["complex_id"] == "js_els":
            t["naver_pending"] = True; t["filtered_url"] = ""; t["naver_pending_59"] = True; t["filtered_url_59"] = ""
    tp = os.path.join(tmp, "naver_targets.json"); json.dump(T, open(tp, "w", encoding="utf-8"), ensure_ascii=False)
    old = (U.DATA, U.NAVER_TGT, U.OUT_JSON, U.STATUS, U.OUT_HTML)
    U.DATA = os.path.join(tmp, "data"); U.NAVER_TGT = tp
    U.OUT_JSON = os.path.join(tmp, "data", "complexes_data.json"); U.STATUS = os.path.join(tmp, "data", "complexes_status.json"); U.OUT_HTML = os.path.join(tmp, "complexes.html")
    U.NAVER_CSV = os.path.join(tmp, "data", "naver_asks_daily.csv"); U.NAVER59_CSV = os.path.join(tmp, "data", "naver_asks_daily59.csv"); U.NAVER59_CSV_LEGACY = os.path.join(tmp, "data", "naver_weekly59.csv"); U.NAVER_X_CSV = os.path.join(tmp, "data", "naver_asks_daily_extra.csv")
    cfg = json.load(open(os.path.join(ROOT, "complexes_config.json"), encoding="utf-8"))
    data, _ = U.build_data(cfg)
    C = {c["id"]: c for c in data["complexes"]}
    for size, get in (("84", lambda c: c), ("59", lambda c: c.get("s59") or {})):
        g = lambda i: get(C[i]).get("nv_state")
        check("%s: URL은 있는데 최신 날짜(12-10) 읽기 없음 → unread (래미안원베일리)" % size, g("bp_onebailey") == "unread", g("bp_onebailey"))
        check("%s: URL 없음(pending) → url_pending (js_els)" % size, g("js_els") == "url_pending", g("js_els"))
    check("84: 매물 0건 읽음(목동 14단지) → zero, 읽지 않음 아님", C["md_14"]["nv_state"] == "zero", C["md_14"]["nv_state"])
    check("59: 매물 0건 읽음(시범우성·시범현대) → zero", C["bd_sb_woosung"]["s59"]["nv_state"] == "zero" and C["bd_sb_hyundai"]["s59"]["nv_state"] == "zero")
    check("읽은 단지는 read", C["dc_eunma"]["nv_state"] == "read" and C["bp_acro"]["s59"]["nv_state"] == "read")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("RESULT", sum(1 for _, c in ok if c), "/", len(ok)); sys.exit(0 if all(c for _, c in ok) else 1)
