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
check("자료 없는 단지는 빈 배열(이어붙이기 없음)", C["md_7"]["deals"] == [])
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
