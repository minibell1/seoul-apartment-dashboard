"""오프라인 검증: 가상(테스트 전용) 실거래로 빌드 로직·화면을 확인. 실제 산출물은 건드리지 않음."""
import json, os, sys, shutil, statistics, tempfile, random
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import update_complexes as U
tmp = tempfile.mkdtemp(prefix="cxtest_")
U.RAW = os.path.join(tmp, "raw"); U.DATA = os.path.join(tmp, "data"); os.makedirs(U.RAW); os.makedirs(U.DATA)
U.OUT_JSON = os.path.join(U.DATA, "complexes_data.json"); U.STATUS = os.path.join(U.DATA, "complexes_status.json")
U.OUT_HTML = os.path.join(HERE, "fixture_complexes.html")
shutil.copy(os.path.join(ROOT, "data", "asking_prices.csv"), os.path.join(U.DATA, "asking_prices.csv")); U.ASK = os.path.join(U.DATA, "asking_prices.csv")
# 네이버 일일 호가(가상 2일): 12-03은 실제 시드, 12-02는 테스트용으로 만든 값(선경 −2억 최대 하락, 5단지 −1억, 시범 −0.5억)
import csv as _csv
U.NAVER_CSV = os.path.join(U.DATA, "naver_asks_daily.csv"); U.NAVER_X_CSV = os.path.join(U.DATA, "naver_asks_daily_extra.csv")
_real = list(_csv.DictReader(open(os.path.join(ROOT, "data", "naver_asks_daily.csv"), encoding="utf-8-sig")))
_real = [r for r in _real if r["date"] == "2026-12-03"]
_bump = {"dc_sunkyung": 20000, "gp_jugong5": 10000, "yd_sibum": 5000}
_prev = []
for r in _real:
    q = dict(r); q["date"] = "2026-12-02"; q["read_at"] = "2026-12-02 10:00 KST"; q["notes"] = "테스트용 가상 전일 값"
    if q["lowest_ask_manwon"]:
        q["lowest_ask_manwon"] = str(int(q["lowest_ask_manwon"]) + _bump.get(q["complex_id"], 0))
        if q["second_price_manwon"]: q["second_price_manwon"] = str(max(int(q["second_price_manwon"]), int(q["lowest_ask_manwon"])))
    q["header_count"] = str(int(q["header_count"]) + (3 if q["complex_id"] == "dc_eunma" else 0))
    _prev.append(q)
with open(U.NAVER_CSV, "w", encoding="utf-8", newline="") as f:
    w = _csv.DictWriter(f, fieldnames=list(_real[0].keys())); w.writeheader(); w.writerows(_prev + _real)
shutil.copy(os.path.join(ROOT, "data", "naver_asks_daily_extra.csv"), U.NAVER_X_CSV)
cfg = json.load(open(U.CFG, encoding="utf-8"))
random.seed(7)
def item(nm, umd, area, price, y, m, d, fl, cancel=False):
    return {"aptNm": nm, "umdNm": umd, "excluUseAr": str(area), "dealAmount": "{:,}".format(price), "dealYear": str(y), "dealMonth": str(m), "dealDay": str(d),
            "floor": str(fl), "cdealType": "O" if cancel else "", "cdealDay": "26.11.20" if cancel else "", "dealingGbn": "중개거래", "aptDong": "", "rgstDate": ""}
files = {}
def put(lawd, y, m, it): files.setdefault((lawd, "%04d%02d" % (y, m)), []).append(it)
for y in range(2020, 2027):
    for m in range(1, 13):
        if (y, m) > (2026, 11): break
        base = 200000 + (y - 2020) * 25000 + m * 800
        for k in range(random.randint(0, 4)):
            put("11680", y, m, item("은마", "대치동", 84.43, base + random.randint(-15000, 15000), y, m, random.randint(1, 28), random.randint(1, 14)))
        put("11680", y, m, item("은마", "대치동", 76.79, base - 30000, y, m, 10, 5))
put("11680", 2026, 11, item("은마", "대치동", 84.43, 999999, 2026, 11, 5, 9, cancel=True))
put("11680", 2026, 11, item("은마", "개포동", 84.43, 111111, 2026, 11, 6, 3))
put("11680", 2026, 11, item("현대14차", "압구정동", 84.98, 526000, 2026, 11, 13, 5))
put("11680", 2026, 5, item("현대10차", "압구정동", 84.9, 660000, 2026, 5, 20, 7))
put("11650", 2026, 11, item("래미안 원베일리", "반포동", 84.97, 520000, 2026, 11, 3, 20))
put("11650", 2026, 11, item("래미안원베일리", "반포동", 84.97, 575000, 2026, 11, 8, 11))
# 중복 신고 검증용(가상): 같은 계약일·금액·층·면적·단지명·동 2회 → 1건만 남아야 함
def itd(nm, umd, area, price, y, m, d, fl, dong, cancel=False):
    x = item(nm, umd, area, price, y, m, d, fl, cancel); x["aptDong"] = dong; return x
for _ in range(3): put("11680", 2025, 6, itd("은마", "대치동", 84.43, 345678, 2025, 6, 17, 7, "28"))     # 3회 → 1건
put("11680", 2025, 6, itd("은마", "대치동", 84.43, 345999, 2025, 6, 17, 7, "28"))                    # 같은 날·층, 금액 다름 → 별개
put("11680", 2025, 6, itd("은마", "대치동", 84.43, 345678, 2025, 6, 17, 7, "31"))                    # 동 다름 → 별개
put("11680", 2025, 7, itd("은마", "대치동", 84.43, 356789, 2025, 7, 3, 9, "28", cancel=True))       # 해제 + 같은 조건 유효 → 둘 다 유지
put("11680", 2025, 7, itd("은마", "대치동", 84.43, 356789, 2025, 7, 3, 9, "28"))
# 낮은 층 표시 검증용(가상): 반포자이 2층 거래가 최근 거래
put("11650", 2026, 9, item("반포자이", "반포동", 84.94, 400000, 2026, 9, 10, 2))
# 표본 적음: 목동7 32평 1건
put("11470", 2026, 8, item("목동신시가지7", "목동", 89.05, 305000, 2026, 8, 12, 6))
# 여러 단지 합산: 마포래미안푸르지오 1단지·4단지
put("11440", 2025, 3, item("마포래미안푸르지오1단지", "아현동", 84.59, 200000, 2025, 3, 3, 8))
put("11440", 2025, 4, item("마포래미안푸르지오4단지", "아현동", 84.39, 210000, 2025, 4, 4, 9))
put("11440", 2025, 5, item("마포래미안푸르지오4단지", "아현동", 84.39, 220000, 2025, 5, 5, 10))
for (l, ym), its in files.items():
    json.dump({"lawd": l, "ym": ym, "totalCount": len(its), "fetched_at": "2026-11-29T03:00:00", "items": its}, open(os.path.join(U.RAW, "%s_%s.json" % (l, ym)), "w"), ensure_ascii=False)
ok = []
def check(name, cond): ok.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name)
assert U.cmd_build(cfg) == 0
D = json.load(open(U.OUT_JSON, encoding="utf-8")); C = {c["id"]: c for c in D["complexes"]}
e = C["dc_eunma"]
check("면적 범위 밖(76.79) 제외", all(84 <= d[3] <= 85.99 for d in e["deals"]))
check("다른 법정동 제외", all(d[1] != 111111 for d in e["deals"]))
check("해제 거래는 목록에 남고 표시됨", any(d[4] == 1 and d[1] == 999999 for d in e["deals"]))
check("해제 거래는 최근 거래에서 제외", e["stats"]["last"] and max(d[0] for d in e["deals"] if not d[4]) == e["stats"]["last"])
v = [d for d in e["deals"] if not d[4]]
m11 = [d[1] for d in v if d[0].startswith("2026-11")]
mm = {m[0]: m for m in e["monthly"]}
check("월 중위 = 해제 제외 중앙값", (not m11) or mm["2026-11"][1] == int(round(statistics.median(m11))))
check("해제 999999가 중위에 영향 없음", all(m[1] < 999999 for m in e["monthly"]))
check("단지명 공백 정규화(래미안 원베일리)", len(C["bp_onebailey"]["deals"]) == 2)
check("압구정 현대 10·13·14차 합산", len(C["apgu_hd101314"]["deals"]) == 2)
check("호가 시드 47행 모두 반영", sum(len(c["asking"]) for c in D["complexes"]) == 47)
check("자료 없는 단지는 빈 배열(이어붙이기 없음)", C["md_5"]["deals"] == [])
ed = [d for d in e["deals"] if d[0] == "2025-06-17" and d[2] == 7]
check("중복 신고 3회 → 1건만 유지", sum(1 for d in ed if d[1] == 345678 and d[7] == "28") == 1)
check("같은 날·층·금액 다름은 별개로 유지", any(d[1] == 345999 for d in ed))
check("동이 다르면 별개로 유지", any(d[1] == 345678 and d[7] == "31" for d in ed))
check("해제 거래와 같은 조건의 유효 거래는 둘 다 유지", sorted(d[4] for d in e["deals"] if d[1] == 356789) == [0, 1])
check("중복 제외 건수 기록(stats.n_dup=2)", e["stats"]["n_dup"] == 2)
R = json.load(open(os.path.join(U.DATA, "match_report.json"), encoding="utf-8"))
check("match_report에 단지별 중복 제외 건수", R["dc_eunma"]["dup_removed"] == 2 and R["md_7"]["dup_removed"] == 0)
k7 = C["md_7"]["stats"]
check("표본 적음 판단 자료(n_since2024=1 < small_n)", k7["n_since2024"] == 1 and D["meta"]["small_n"] == 5)
done = U.complete_through("2026-11-29")
check("완결월 계산(11-29 기준 → 2026-09)", done == "2026-09" and D["meta"]["complete_through"] == done)
vv = [d[1] for d in e["deals"] if not d[4] and "2026-07" <= d[0][:7] <= "2026-09"]
check("3개월 중위는 신고 진행 중인 달 제외(07~09)", e["stats"]["recent3_to"] == "2026-09" and e["stats"]["recent3_from"] == "2026-07"
      and e["stats"]["recent3_median"] == (int(round(statistics.median(vv))) if vv else None) and e["stats"]["recent3_n"] == len(vv))
mp = C["mp_raepu"]["parts"]
check("여러 단지 합산 → 단지별 건수·중위", [(p[0], p[1], p[2]) for p in mp] == [("마포래미안푸르지오1단지", 1, 200000), ("마포래미안푸르지오4단지", 2, 215000)])
check("단일 단지는 parts 없음", C["bp_onebailey"]["parts"] == [])
N = {c["id"]: c.get("naver") or [] for c in D["complexes"]}
check("네이버 일일 호가: 27개 단지 모두 2일치", len(N) == 27 and all(len(v) == 2 for v in N.values()))
check("네이버 meta(기준 시각·일수)", D["meta"]["naver_days"] == 2 and D["meta"]["naver_last_date"] == "2026-12-03" and D["meta"]["naver_last_read"].endswith("KST"))
check("네이버 전일 대비 계산 자료(선경 37억→35억)", [x["p"] for x in N["dc_sunkyung"]] == [370000, 350000])
check("상도 2단지 네이버 값 있음", all(N[k][-1]["p"] and N[k][-1]["n"] for k in ("dj_nobility", "dj_parkxi")))
check("참고 읽기는 naver_extra로만(본 시리즈와 분리)", set(C["bp_sbp2"]["naver_extra"]) == {"extra_92"} and N["bp_sbp2"][-1]["p"] == 440000
      and set(C["md_7"]["naver_extra"]) == {"extra_supply_88_91"})
check("네이버 링크 = 필터된 fin.land 목록", all(c["naver_url"].startswith("https://fin.land.naver.com/") for c in D["complexes"]))
check("메모는 최신 행에만 포함(용량)", all("note" not in v[0] and "note" in v[-1] for v in N.values()))
before = open(U.OUT_HTML, encoding="utf-8").read()
_good_nv = open(U.NAVER_CSV, "rb").read()
open(U.NAVER_CSV, "ab").write(_good_nv.splitlines(True)[-1])          # 마지막 행 중복
rc = U.cmd_build(cfg)
check("네이버 CSV 날짜·단지 중복 → 빌드 실패, 기존 HTML 유지", rc == 2 and open(U.OUT_HTML, encoding="utf-8").read() == before)
open(U.NAVER_CSV, "wb").write(_good_nv); assert U.cmd_build(cfg) == 0
before = open(U.OUT_HTML, encoding="utf-8").read()
bad = os.path.join(U.DATA, "asking_prices.csv"); good = open(bad, "rb").read()
open(bad, "w", encoding="utf-8").write("date,complex_id,lowest_ask_manwon\n2026-13-01,dc_eunma,abc\n")
rc = U.cmd_build(cfg)
check("잘못된 호가 CSV → 빌드 실패, 기존 HTML 유지", rc == 2 and open(U.OUT_HTML, encoding="utf-8").read() == before)
check("실패 상태 기록", json.load(open(U.STATUS, encoding="utf-8"))["status"] == "FAILED")
open(bad, "wb").write(good); U.cmd_build(cfg)
check("재빌드 동일 → NO_CHANGE(멱등)", U.cmd_build(cfg) == 0 and json.load(open(U.STATUS, encoding="utf-8"))["status"] == "NO_CHANGE")
print("RESULT", sum(1 for _, c in ok if c), "/", len(ok))
h = open(U.OUT_HTML, encoding="utf-8").read().replace("<h1>대표단지 실거래·호가 관찰</h1>", "<h1>대표단지 실거래·호가 관찰 <span style=\"color:#D93A3A\">[테스트용 가상 실거래]</span></h1>", 1)
open(U.OUT_HTML, "w", encoding="utf-8").write(h)
print("fixture:", U.OUT_HTML)
