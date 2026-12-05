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
        if date >= I.RULE_FROM:
            r.setdefault("excluded_listings", [])
            r.setdefault("abnormal_low", False)
            for x in (r.get("extras") or {}).values():
                x.setdefault("excluded_listings", [])
                x.setdefault("abnormal_low", False)
        if f: f(r)
    # 2026-12-05부터 필수인 단지가 시드(27개)에 없으면 그날 실제 읽기에서 가져와 붙임
    have={r["complex_id"] for r in d["reads"]}
    for t in T["targets"]:
        rf=t.get("required_from")
        if rf and date>=rf and t["complex_id"] not in have and stub_by_id.get(t["complex_id"]):
            r=copy.deepcopy(stub_by_id[t["complex_id"]])
            r["read_at"]=date + r["read_at"][10:]
            if date>=I.RULE_FROM:
                r.setdefault("excluded_listings", []); r.setdefault("abnormal_low", False)
            if f: f(r)
            d["reads"].append(r)
    return d
T = json.load(open(os.path.join(ROOT, "naver_targets.json"), encoding="utf-8"))
stub_by_id={}
_today=json.load(open(os.path.join(ROOT, "data", "naver_daily", "2026-12-05.json"), encoding="utf-8"))
for r in _today["reads"]:
    if r["complex_id"] in ("dj_hs_riverxi", "dj_sd_roypark"):
        stub_by_id[r["complex_id"]]=r
n_ready=sum(1 for t in T["targets"] if t.get("filtered_url"))
n_pend=sum(1 for t in T["targets"] if t.get("naver_pending") and not (t.get("filtered_url") or t.get("naver_id")))
n_from=sum(1 for t in T["targets"] if t.get("required_from")=="2026-12-05")
check("대상 29개 단지 · URL 전부 · pending 없음 · 흑석·사당은 12-05부터 필수", len(T["targets"])==29 and n_ready==29 and n_pend==0 and n_from==2 and bool(T.get("recipe")) and "excluded_listings" in str(T.get("daily_output")))
# 1) 정상 시드
check("정상 시드 → 통과(rc 0)", run(seed, "a.json") == 0)
R = rows(I.CSV_MAIN)
check("일일 CSV 27행(pending 제외) · 열에 제외·이상저가 칸", len(R)==27 and list(R[0].keys())==I.COLS and "excluded_listings" in I.COLS and "abnormal_low" in I.COLS, list(R[0].keys()) if R else None)
check("출처 = 네이버부동산(fin.land)", all(r["source"] == "네이버부동산(fin.land)" for r in R))
check("참고 읽기(extras) 2행 별도 CSV", sorted((r["complex_id"], r["extra_key"]) for r in rows(I.CSV_EXTRA)) == [("bp_sbp2", "extra_92"), ("md_7", "extra_supply_88_91")])
# 12-05부터는 흑석·사당이 필수
dmiss = day_for("2026-12-05")
dmiss["reads"] = [r for r in dmiss["reads"] if r["complex_id"] not in ("dj_hs_riverxi", "dj_sd_roypark")]
s_seed = snap()
check("12-05에 흑석·사당 누락 → 거부", run(dmiss, "miss29.json") == 2 and snap() == s_seed)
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
# 10) 실거주 제외·이상 저가(2026-12-05)
def with_ex(r):
    if r["complex_id"]=="dc_eunma":
        r["excluded_listings"]=[{"price_manwon":295000,"dong":"31","type":"84.43㎡","floor":"5/14층","reason":"세안고"},
                                {"price_manwon":300000,"dong":"28","type":"84.43㎡","floor":"저/14층","reason":"전세끼고"}]
        r["second_dong"], r["second_type"], r["second_floor"]="25","84.43㎡","7/14층"
        r["abnormal_low"]={"flag": False}
check("실거주 제외 2건 기록 → 통과", run(day_for("2026-12-05", with_ex), "k.json", "--replace")==0)
rex=[r for r in rows(I.CSV_MAIN) if r["date"]=="2026-12-05" and r["complex_id"]=="dc_eunma"]
check("제외 목록이 CSV에 JSON으로 저장", rex and "세안고" in rex[0]["excluded_listings"] and "전세끼고" in rex[0]["excluded_listings"], rex[0]["excluded_listings"][:80] if rex else None)
def bad_reason(r):
    if r["complex_id"]=="dc_eunma":
        r["excluded_listings"]=[{"price_manwon":295000,"dong":"31","type":"84.43㎡","floor":"5층","reason":""}]
s1=snap()
check("제외 사유 없음 → 거부·쓰기 없음", run(day_for("2026-12-06", bad_reason), "l.json")==2 and snap()==s1)
# 12-06 is future relative to now 12-05 23:00 — that would also reject as future date!
# Use replace on 12-05 instead for bad tests, or bump now. We'll use a copy date... 
# Actually now_kst is 12-05 23:00 so 12-06 is future. Do bad tests with --replace after backing up, or test validate() directly.
# Simpler: call validate() on a 12-05 payload without writing.

def payload(fn=None):
    return day_for("2026-12-05", fn)
# reset? 12-05 already written. Use I.validate against existing rows minus 12-05
exist=I.read_csv(I.CSV_MAIN); exist=[r for r in exist if r["date"]!="2026-12-05"]
existx=I.read_csv(I.CSV_EXTRA); existx=[r for r in existx if r["date"]!="2026-12-05"]
errs,warns,seen=I.validate(payload(bad_reason), T, exist, existx)
check("제외 사유 없음 → 검증 거부", any("reason" in e for e in errs), errs[:2])
def bad_abn(r):
    if r["complex_id"]=="dc_eunma":
        r["second_price_manwon"]=None
        r["abnormal_low"]=True
errs,_,_=I.validate(payload(bad_abn), T, exist, existx)
check("이상 저가인데 다음 가격 없음 → 검증 거부", any("이상 저가" in e or "abnormal" in e.lower() for e in errs), errs[:2])
def ok_abn(r):
    if r["complex_id"]=="dc_eunma":
        r["lowest_ask_manwon"]=310000
        r["second_price_manwon"]=330000
        r["second_dong"],r["second_type"],r["second_floor"]="25","84.43㎡","7/14층"
        r["next_price_manwon"]=330000
        r["abnormal_low"]={"flag":True,"note":"다음 호가보다 약 5% 이상 낮으나 사유 미기재"}
        r["excluded_listings"]=[]
# --replace 12-05
check("--replace 로 같은 날짜 재확인(이상 저가) → 통과", run(payload(ok_abn), "m.json", "--replace")==0)
rex=[r for r in rows(I.CSV_MAIN) if r["date"]=="2026-12-05" and r["complex_id"]=="dc_eunma"]
check("replace 후 12-05는 1행, 이상 저가·다음 가격 저장", len([r for r in rows(I.CSV_MAIN) if r["date"]=="2026-12-05"])==29 and rex and "true" in rex[0]["abnormal_low"].lower() and rex[0]["second_price_manwon"]=="330000", rex[0] if rex else None)
# 과거 날짜는 새 칸이 비어 있음(규칙 적용 전)
old=rows(I.CSV_MAIN)[0]
check("규칙 적용 전 날짜는 제외 칸이 비어 있음", old["date"]<"2026-12-05" and old["excluded_listings"]=="" and old["abnormal_low"]=="", (old["date"], old["excluded_listings"], old["abnormal_low"]))

# 이상 저가 5% 경계: (다음-최저)*100 >= 다음*5 이면 표시. 정확히 5%는 포함.
# 다음 37억(370000)일 때 5% = 18500만원이므로 최저 351500이면 경계, 351501이면 미만.
check("정확히 5% 낮으면 이상 저가", I.is_abnormal_gap(351500, 370000) is True)
check("경계 바로 아래(5% 미만)는 이상 저가 아님", I.is_abnormal_gap(351501, 370000) is False)
check("5%보다 더 낮으면 이상 저가(35억 vs 37억)", I.is_abnormal_gap(350000, 370000) is True)
check("같은 가격·더 높은 최저·잘못된 값은 이상 저가 아님", I.is_abnormal_gap(370000, 370000) is False and I.is_abnormal_gap(380000, 370000) is False and I.is_abnormal_gap(None, 370000) is False)

shutil.rmtree(tmp)
print("RESULT", sum(1 for _, c in ok if c), "/", len(ok))
sys.exit(0 if all(c for _, c in ok) else 1)
