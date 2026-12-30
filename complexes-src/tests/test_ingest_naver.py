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
n_from6=sum(1 for t in T["targets"] if t.get("required_from")=="2026-12-06")
n_from7=sum(1 for t in T["targets"] if t.get("required_from")=="2026-12-07")
n_from8=sum(1 for t in T["targets"] if t.get("required_from")=="2026-12-08")
check("대상 54개 단지 · URL 54·84 pending 0(12-14 새 5곳 URL 반영, 12-10 추가 9곳 URL 반영, required_from 12-10) · 12-07 추가 6곳·12-08 올림픽훼밀리타운 URL 반영 · 흑석·사당은 12-05부터, 한가람·강촌·대치미도·트리지움은 12-06부터, 12-07 추가는 12-07부터, 올림픽훼밀리타운(610, 59 없음)은 12-08부터 필수", len(T["targets"])==54 and n_ready==54 and n_pend==0 and sum(1 for t in T["targets"] if t.get("required_from")=="2026-12-10")==9 and n_from8==1 and {t["complex_id"]:(t["naver_id"],t.get("has59")) for t in T["targets"] if t["complex_id"]=="js_olympic_family"}=={"js_olympic_family":("610",False)} and n_from==2 and n_from6==4 and n_from7==6 and {t["complex_id"]:t["naver_id"] for t in T["targets"] if t["complex_id"] in ("dc_mido","js_trigium")}=={"dc_mido":"105","js_trigium":"19127"} and not any(t.get("has59") for t in T["targets"] if t["complex_id"]=="dc_mido") and {t["complex_id"]:t["naver_id"] for t in T["targets"] if t["complex_id"] in ("ys_hangaram","ys_gangchon")}=={"ys_hangaram":"867","ys_gangchon":"761"} and bool(T.get("recipe")) and "excluded_listings" in str(T.get("daily_output")))
check("59 설정: has59 39개(2026-12-30 유사 평형 4곳 + 24 + 12-10 추가 9곳 + 메이플 자이 + 12-24 래미안파인탑 59 자리 64㎡, 센트레빌1·2·리버하임 포함, 선수촌·신동아·대치미도는 59 없음), recipe_59·daily59_output·ingest59 있음", sum(1 for t in T["targets"] if t.get("has59"))==39 and bool(T.get("recipe_59")) and "naver_daily59" in str(T.get("daily59_output")) and "--daily59" in str(T.get("ingest59")) and T.get("weekly59_output",{}).get("alias_of")=="daily59_output")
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

# ---- 59㎡ 일일 호가(--daily59; --weekly59는 같은 동작) ----
I.CSV59 = os.path.join(tmp, "naver_weekly59.csv")
DJ = json.load(open(I.DEALS_JSON, encoding="utf-8"))
C59 = [c for c in DJ["complexes"] if c.get("s59")]
pick = [c["id"] for c in C59 if c["id"] not in ("js_jangmi1", "bp_sbp2", "md_5", "sd_trimage")][:3]  # 12-05 테스트: 12-31부터 필수인 새 슬롯 제외
T59 = copy.deepcopy(T)
for t in T59["targets"]:
    if t["complex_id"] in pick:
        t["filtered_url_59"] = "https://fin.land.naver.com/map?layer=TEST59&tradeTypes=A1"; t["types_59"] = ["80㎡ (전용59)"]; t["naver_pending_59"] = False
    elif t.get("has59"):
        t["filtered_url_59"] = ""; t["types_59"] = []; t["naver_pending_59"] = True  # 테스트는 3개만 필수로
T59p = os.path.join(tmp, "targets59.json"); json.dump(T59, open(T59p, "w", encoding="utf-8"), ensure_ascii=False)
I.TARGETS = T59p
def read59(cid, mult=1.05):
    c = [x for x in C59 if x["id"] == cid][0]; last = [d for d in c["s59"]["deals"] if not d[4]][-1]
    p = int(round(last[1] * mult / 100.0) * 100)
    return {"complex_id": cid, "header_count": 6, "lowest_ask_manwon": p, "lowest_dong": "101", "lowest_type": "80㎡ (전용59)", "lowest_floor": "중/15층",
            "count_at_lowest": 1, "second_price_manwon": p + 3000, "second_dong": "102", "second_type": "80㎡ (전용59)", "second_floor": "고/15층",
            "excluded_listings": [], "abnormal_low": False, "read_at": "2026-12-05 16:30 KST", "notes": "test"}
def day59(date="2026-12-05", ids=None):
    return {"date": date, "reads": [read59(i) for i in (ids or pick)]}
s84 = snap()
check("59 대상 37개(has59 39 − 2026-12-27 호가 제외 시범우성·시범현대 59) · URL 37·pending 0(시범우성·시범현대 59 URL도 반영)", len(I.targets59(T)["targets"])==37 and sum(1 for t in I.targets59(T)["targets"] if t.get("filtered_url") and not t.get("naver_pending"))==37 and not [t["complex_id"] for t in I.targets59(T)["targets"] if t.get("naver_pending")])
rc = I.main([write(day59(), "w59a.json"), "--weekly59", "--no-build", "--dry-run"])
check("59 dry-run → 통과·쓰기 없음", rc == 0 and not os.path.exists(I.CSV59))
rc = I.main([write(day59(), "w59a2.json"), "--daily59", "--no-build", "--dry-run"])
check("59 --daily59 dry-run도 통과", rc == 0 and not os.path.exists(I.CSV59))
rc = I.main([write(day59(), "w59b.json"), "--weekly59", "--no-build"])
R59 = rows(I.CSV59)
check("59 일일 호가 정상(--weekly59 호환) → CSV59 3행·84 CSV는 그대로", rc == 0 and len(R59) == 3 and snap() == s84 and list(R59[0].keys()) == I.COLS, len(R59))
prod_arch=os.path.join(ROOT,"data","naver_daily59","2026-12-05.json")
check("테스트 쓰기가 저장소 59 원본을 덮지 않음", os.path.getsize(prod_arch)>10000)
import notes_log as NL
nlog=os.path.join(tmp,"notes_log.csv")
check("59 ingest가 notes_log.csv를 씀", os.path.exists(nlog) and open(nlog,encoding="utf-8-sig").readline().startswith("date,"))
# 수동 한 줄 넣은 뒤 --replace 해도 남는지
NL.append_manual("2026-12-05","2026-12-05 17:00 KST","md_7","목동7","59","url_fix","테스트 유지",path=nlog)
before=len(NL.read_log(nlog))
check("59 CSV: 규칙 적용 칸(제외 [] · 이상 저가 false)", all(r["excluded_listings"] == "[]" and r["abnormal_low"] == "false" for r in R59))
check("59 같은 날짜 다시 → 거부·쓰기 없음", I.main([write(day59(), "w59c.json"), "--weekly59", "--no-build"]) == 2 and rows(I.CSV59) == R59)
check("59 --replace 로 재확인 통과", I.main([write(day59(), "w59d.json"), "--weekly59", "--no-build", "--replace"]) == 0 and len(rows(I.CSV59)) == 3)
check("59 --replace 후에도 수동 특이사항은 남음", any(r.get("detail")=="테스트 유지" and r.get("source")=="manual" for r in NL.read_log(nlog)))
check("59 URL 있는 단지 누락 → 거부", I.main([write(day59(ids=pick[:2]), "w59e.json"), "--weekly59", "--no-build", "--replace"]) == 2 and len(rows(I.CSV59)) == 3)
no59 = [c["id"] for c in DJ["complexes"] if not c.get("s59")][0]
dx = day59(); dx["reads"].append({**read59(pick[0]), "complex_id": no59})
check("59 대상이 아닌 단지 읽기 → 거부", I.main([write(dx, "w59f.json"), "--weekly59", "--no-build", "--replace"]) == 2)
check("59 규칙 적용 전 날짜(12-04) → 거부", I.main([write(day59("2026-12-04"), "w59g.json"), "--weekly59", "--no-build"]) == 2)
dy = day59(); del dy["reads"][0]["excluded_listings"]
check("59 제외 칸 없는 읽기 → 거부", I.main([write(dy, "w59h.json"), "--weekly59", "--no-build", "--replace"]) == 2)
dz = day59(); dz["reads"][0]["lowest_ask_manwon"] = dz["reads"][0]["lowest_ask_manwon"] * 10; dz["reads"][0]["second_price_manwon"] = dz["reads"][0]["lowest_ask_manwon"] + 3000
check("59 단위 오류(10배) → 거부", I.main([write(dz, "w59i.json"), "--weekly59", "--no-build", "--replace"]) == 2)
da = day59(); da["reads"][0]["abnormal_low"] = {"flag": True, "note": "x"}
check("59 이상 저가 표시인데 차이가 5% 미만 → 거부", I.main([write(da, "w59j.json"), "--weekly59", "--no-build", "--replace"]) == 2)
db = day59(); r0 = db["reads"][0]; r0["second_price_manwon"] = int(r0["lowest_ask_manwon"] * 1.10); r0["abnormal_low"] = {"flag": True, "note": "다음 호가보다 약 5% 이상 낮으나 사유 미기재"}
check("59 이상 저가(10% 차이) 표시 → 통과", I.main([write(db, "w59k.json"), "--weekly59", "--no-build", "--replace"]) == 0 and "true" in [r for r in rows(I.CSV59) if r["complex_id"] == pick[0]][0]["abnormal_low"].lower())

# ---- apply_naver_targets.py ----
import apply_naver_targets as A
TT = copy.deepcopy(T)
th0 = [t for t in TT["targets"] if t["complex_id"] == "ys_hangaram"][0]
th0.update({"filtered_url": "", "types": [], "naver_id": "", "naver_pending": True, "url_verified": False,
            "filtered_url_59": "", "types_59": [], "naver_pending_59": True, "url_verified_59": False})
GOOD = "https://fin.land.naver.com/map?layer=" + "N" * 60 + "&tradeTypes=A1&realEstateTypes=A01-A04-B01&zoom=15"
e, lg, _w = A.apply([{"complex_id": "ys_hangaram", "naver_id": "1234", "naver_name": "한가람", "filtered_url": GOOD, "types": ["114㎡ (전용84.89)"], "filtered_url_59": GOOD, "types_59": ["80㎡ (전용59.88)"]}], TT)
th = [t for t in TT["targets"] if t["complex_id"] == "ys_hangaram"][0]
check("apply: 한가람 84·59 URL 반영 → pending 해제", not e and th["filtered_url"] == GOOD and "naver_pending" not in th and th["naver_pending_59"] is False and th["url_verified"] and th["url_verified_59"], e)
# 이미 있는 84 URL은 덮어쓰지 않음
TT3 = copy.deepcopy(T); old84 = [t for t in TT3["targets"] if t["complex_id"]=="dc_eunma"][0]["filtered_url"]
e, lg, _w = A.apply([{"complex_id": "dc_eunma", "naver_id": "236", "filtered_url": GOOD, "types": ["x"]}], TT3)
# md_7·상도파크자이 59 URL 정렬 토큰
t7=[t for t in T["targets"] if t["complex_id"]=="md_7"][0]
tp=[t for t in T["targets"] if t["complex_id"]=="dj_parkxi"][0]
from lzstring import LZString
import urllib.parse
def layer_raw(u):
    tok=urllib.parse.parse_qs(urllib.parse.urlparse(u).query)["layer"][0]
    return LZString().decompressFromEncodedURIComponent(tok)
check("md_7 59 URL 정렬은 PRICE_ASC", "PRICE_ASC" in (layer_raw(t7["filtered_url_59"]) or "") and "PRmplCE" not in (layer_raw(t7["filtered_url_59"]) or ""))
check("dj_parkxi 59 URL에 PRICE_ASC가 들어 있음", "PRICE_ASC" in (layer_raw(tp["filtered_url_59"]) or "") and "109124" in (layer_raw(tp["filtered_url_59"]) or ""))
check("apply: 기존 84 URL은 유지", not e and [t for t in TT3["targets"] if t["complex_id"]=="dc_eunma"][0]["filtered_url"]==old84 and "유지" in ";".join(lg))
TT2 = copy.deepcopy(T)
e1, _, _w1 = A.apply([{"complex_id": "ys_hangaram", "naver_id": "1", "filtered_url": "https://new.land.naver.com/x", "types": ["a"]}], TT2)
e2, _, _w2 = A.apply([{"complex_id": "dc_eunma", "filtered_url_59": GOOD, "types_59": ["a"]}], TT2)
e3, _, _w3 = A.apply([{"complex_id": "nope", "filtered_url": GOOD, "naver_id": "1", "types": ["a"]}], TT2)
check("apply: 잘못된 주소·59 대상 아님·없는 단지 → 거부, 목록 그대로", e1 and e2 and e3 and TT2 == T)

# 11) 매물 0건(빈 목록)은 '그날 0건'이라는 정상 읽기(없음 아님) — 가격 없이 통과, 가격이 있으면 거부
def zero(r):
    if r["complex_id"] == "dc_sunkyung":
        r.update(header_count=0, lowest_ask_manwon=None, lowest_dong=None, lowest_type=None, lowest_floor=None, count_at_lowest=None,
                 second_price_manwon=None, second_dong=None, second_type=None, second_floor=None, excluded_listings=[], abnormal_low=False)
sz = snap()
check("매물 0건(가격 없음·제외 없음) 읽기 → 통과", run(day_for("2026-12-05", zero), "z0.json", "--replace") == 0)
rz = [r for r in rows(I.CSV_MAIN) if r["date"] == "2026-12-05" and r["complex_id"] == "dc_sunkyung"]
check("0건 행: header_count 0 · 가격 비어 있음 · 이전 값 이어쓰기 없음", len(rz) == 1 and rz[0]["header_count"] == "0" and rz[0]["lowest_ask_manwon"] == "", rz)
sz2 = snap()
def zero_bad(r):
    zero(r)
    if r["complex_id"] == "dc_sunkyung": r["lowest_ask_manwon"] = 350000
check("매물 0건인데 가격이 있으면 → 거부, 파일 그대로", run(day_for("2026-12-05", zero_bad), "z1.json", "--replace") == 2 and snap() == sz2)
def zero_ex(r):
    zero(r)
    if r["complex_id"] == "dc_sunkyung": r["excluded_listings"] = [{"price_manwon": 1, "dong": "1", "type": "84", "floor": "1/2층", "reason": "세안고"}]
check("매물 0건인데 제외 매물이 있으면 → 거부", run(day_for("2026-12-05", zero_ex), "z2.json", "--replace") == 2 and snap() == sz2)
check("원래 읽기로 되돌림(--replace) → 통과", run(day_for("2026-12-05", with_ex), "z3.json", "--replace") == 0)

shutil.rmtree(tmp)
print("RESULT", sum(1 for _, c in ok if c), "/", len(ok))
sys.exit(0 if all(c for _, c in ok) else 1)
