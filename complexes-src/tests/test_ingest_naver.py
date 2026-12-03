"""ingest_naver.py 검증: 임시 폴더에서만 실행(실제 data/는 건드리지 않음)."""
import copy, csv, json, os, shutil, sys, tempfile
from datetime import datetime
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import ingest_naver as I
tmp = tempfile.mkdtemp(prefix="nvtest_")
I.DATA = tmp; I.CSV_MAIN = os.path.join(tmp, "naver_asks_daily.csv"); I.CSV_EXTRA = os.path.join(tmp, "naver_asks_daily_extra.csv")
I.DEALS_JSON = os.path.join(ROOT, "data", "complexes_data.json")          # 읽기 전용(최근 실거래 기준값)
I.now_kst = lambda: datetime(2026, 12, 5, 23, 0)                          # 테스트 기준 '지금' 고정
seed = json.load(open(os.path.join(ROOT, "data", "naver_daily", "2026-12-03.json"), encoding="utf-8"))
ok = []
def check(n, c, extra=""): ok.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + (" " + str(extra) if extra else ""))
def write(day, name):
    p = os.path.join(tmp, name); json.dump(day, open(p, "w", encoding="utf-8"), ensure_ascii=False); return p
def snap():
    return tuple(open(p, "rb").read() if os.path.exists(p) else None for p in (I.CSV_MAIN, I.CSV_EXTRA))
def run(day, name, *extra):
    return I.main([write(day, name), "--no-build", *extra])
def rows(p):
    return list(csv.DictReader(open(p, encoding="utf-8-sig"))) if os.path.exists(p) else []
def day_for(date, f=None):
    d = copy.deepcopy(seed); d["date"] = date
    for r in d["reads"]:
        r["read_at"] = date + r["read_at"][10:]
        for x in (r.get("extras") or {}).values():
            if x.get("read_at"): x["read_at"] = date + x["read_at"][10:]
        if f: f(r)
    return d
T = json.load(open(os.path.join(ROOT, "naver_targets.json"), encoding="utf-8"))
check("대상 27개 단지 · 읽는 법 포함", len(T["targets"]) == 27 and T.get("recipe") and all(t["filtered_url"].startswith("https://fin.land.naver.com/") for t in T["targets"]))
# 1) 정상 시드
check("정상 시드 → 통과(rc 0)", run(seed, "a.json") == 0)
R = rows(I.CSV_MAIN)
check("일일 CSV 27행 · 열 순서", len(R) == 27 and list(R[0].keys()) == I.COLS, list(R[0].keys()) if R else None)
check("출처 = 네이버부동산(fin.land)", all(r["source"] == "네이버부동산(fin.land)" for r in R))
check("참고 읽기(extras) 2행 별도 CSV", sorted((r["complex_id"], r["extra_key"]) for r in rows(I.CSV_EXTRA)) == [("bp_sbp2", "extra_92"), ("md_7", "extra_supply_88_91")])
# 2) 같은 날짜 다시 → 거부, 파일 그대로
s0 = snap()
check("같은 날짜·단지 중복 → 거부", run(seed, "b.json") == 2 and snap() == s0)
# 3) 누락
d = day_for("2026-12-04"); d["reads"] = d["reads"][:-1]
check("단지 누락 → 거부·쓰기 없음", run(d, "c.json") == 2 and snap() == s0)
# 4) 10배 가드
def tenx(r):
    if r["complex_id"] == "dc_eunma": r["lowest_ask_manwon"] //= 10; r["second_price_manwon"] //= 10
check("10배 단위 오류(은마 31억→3.1억) → 거부·쓰기 없음", run(day_for("2026-12-04", tenx), "d.json") == 2 and snap() == s0)
def big(r):
    if r["complex_id"] == "js_els": r["lowest_ask_manwon"] *= 10; r["second_price_manwon"] *= 10
check("10배 큰 값(엘스 28.5억→285억) → 거부", run(day_for("2026-12-04", big), "d2.json") == 2 and snap() == s0)
# 5) 억 단위 입력
def eok(r):
    if r["complex_id"] == "bp_acro": r["lowest_ask_manwon"] = 45; r["second_price_manwon"] = None
check("억 단위(45) 입력 → 범위 오류로 거부", run(day_for("2026-12-04", eok), "e.json") == 2 and snap() == s0)
# 6) 미래 시각
def fut(r):
    if r["complex_id"] == "dc_eunma": r["read_at"] = "2026-12-04 23:59 KST"
d6 = day_for("2026-12-04", fut)
I.now_kst = lambda: datetime(2026, 12, 4, 20, 0)
check("지금보다 늦은 read_at → 거부", run(d6, "f.json") == 2 and snap() == s0)
check("미래 날짜 파일 → 거부", run(day_for("2026-12-05"), "f2.json") == 2 and snap() == s0)
I.now_kst = lambda: datetime(2026, 12, 5, 23, 0)
# 7) 두 번째 가격 < 최저가, 최저가 매물 수 > 매물 수
def sec(r):
    if r["complex_id"] == "yd_sibum": r["second_price_manwon"] = r["lowest_ask_manwon"] - 1000
check("두 번째 가격 < 최저가 → 거부", run(day_for("2026-12-04", sec), "g.json") == 2 and snap() == s0)
def kk(r):
    if r["complex_id"] == "mp_raepu": r["count_at_lowest"] = r["header_count"] + 1
check("최저가 매물 수 > 매물 수 → 거부", run(day_for("2026-12-04", kk), "h.json") == 2 and snap() == s0)
# 8) 정상 2일째(소폭 변동) → 54행, 기존 행 보존(추가 전용)
def small(r):
    if r["complex_id"] == "dc_sunkyung": r["lowest_ask_manwon"] -= 5000; r["second_price_manwon"] = r["lowest_ask_manwon"] + 1000
check("정상 2일째 → 통과", run(day_for("2026-12-04", small), "i.json") == 0)
R2 = rows(I.CSV_MAIN)
check("추가 전용: 54행이고 첫 27행 그대로", len(R2) == 54 and R2[:27] == R)
check("2일째 값 반영(선경 35억→34.5억)", [r["lowest_ask_manwon"] for r in R2 if r["complex_id"] == "dc_sunkyung"] == ["350000", "345000"])
# 9) --accept-outlier: 사람이 화면을 다시 확인한 경우만 허용
d9 = day_for("2026-12-05", tenx)
check("10배 가드는 --accept-outlier 없이는 거부", run(d9, "j.json") == 2)
check("--accept-outlier dc_eunma 로만 통과", run(d9, "j.json", "--accept-outlier", "dc_eunma") == 0)
shutil.rmtree(tmp)
print("RESULT", sum(1 for _, c in ok if c), "/", len(ok))
sys.exit(0 if all(c for _, c in ok) else 1)
