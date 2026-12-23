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
# 네이버 일일 호가(가상 2일): 12-03은 규칙 적용 전(선경 37억 등), 12-05는 실거주 규칙 적용일(같은 시드 가격 + 제외·이상 저가 예시)
import csv as _csv, json as _json
U.NAVER_CSV = os.path.join(U.DATA, "naver_asks_daily.csv"); U.NAVER_X_CSV = os.path.join(U.DATA, "naver_asks_daily_extra.csv")
_allnv = list(_csv.DictReader(open(os.path.join(ROOT, "data", "naver_asks_daily.csv"), encoding="utf-8-sig")))
_real = [r for r in _allnv if r["date"] == "2026-12-03"]
_new05 = [r for r in _allnv if r["date"] == "2026-12-05" and r["complex_id"] in ("dj_hs_riverxi", "dj_sd_roypark")]
_cols = list(dict.fromkeys(list(_real[0].keys()) + ["second_dong","second_type","second_floor","excluded_listings","abnormal_low"]))
_bump = {"dc_sunkyung": 20000, "gp_jugong5": 10000, "yd_sibum": 5000}
_prev, _cur = [], []
for r in _real:
    q = dict(r); q["date"] = "2026-12-03"; q["read_at"] = "2026-12-03 13:53 KST"; q["notes"] = "테스트용 규칙 적용 전 값"
    if q["lowest_ask_manwon"]:
        q["lowest_ask_manwon"] = str(int(q["lowest_ask_manwon"]) + _bump.get(q["complex_id"], 0))
        if q["second_price_manwon"]: q["second_price_manwon"] = str(max(int(q["second_price_manwon"]), int(q["lowest_ask_manwon"])))
    q["header_count"] = str(int(q["header_count"]) + (3 if q["complex_id"] == "dc_eunma" else 0))
    q["excluded_listings"] = q["abnormal_low"] = ""
    _prev.append(q)
    n = dict(r); n["date"] = "2026-12-05"; n["read_at"] = "2026-12-05 15:00 KST"; n["notes"] = "테스트용 실거주 규칙 적용"
    n["excluded_listings"] = "[]"; n["abnormal_low"] = "false"
    if n["complex_id"] == "dc_sunkyung":
        # 오늘 최저(35억)보다 싼 세안고가 있어 규칙 변경이 최저에 영향을 줌 → 기준 변경
        n["excluded_listings"] = _json.dumps([
            {"price_manwon": 330000, "dong": "3", "type": "84.43㎡", "floor": "저/15층", "reason": "세안고"},
        ], ensure_ascii=False)
    if n["complex_id"] == "dc_eunma":
        n["header_count"] = str(int(n["header_count"]) + 2)
        n["excluded_listings"] = _json.dumps([
            {"price_manwon": 295000, "dong": "31", "type": "84.43㎡", "floor": "5/14층", "reason": "세안고"},
            {"price_manwon": 300000, "dong": "28", "type": "84.43㎡", "floor": "저/14층", "reason": "세끼고"},
        ], ensure_ascii=False)
        n["second_price_manwon"] = "330000"
        n["second_dong"], n["second_type"], n["second_floor"] = "25", "84.43㎡", "7/14층"
        n["abnormal_low"] = _json.dumps({"flag": True, "price_manwon": int(n["lowest_ask_manwon"]), "dong": n.get("lowest_dong") or "", "type": n.get("lowest_type") or "", "floor": n.get("lowest_floor") or "", "note": "다음 호가보다 약 5% 이상 낮으나 사유 미기재"}, ensure_ascii=False)
    _cur.append(n)
for r in _new05:
    n = dict(r); n["date"] = "2026-12-05"; n["read_at"] = "2026-12-05 15:00 KST"; n["notes"] = "테스트용 실거주 규칙 적용"
    n.setdefault("excluded_listings", n.get("excluded_listings") or "[]")
    n.setdefault("abnormal_low", n.get("abnormal_low") or "false")
    _cur.append(n)
with open(U.NAVER_CSV, "w", encoding="utf-8", newline="") as f:
    w = _csv.DictWriter(f, fieldnames=_cols, extrasaction="ignore"); w.writeheader(); w.writerows(_prev + _cur)
# extras: 12-03 규칙 전 + 12-05 규칙 적용(값은 시드 복사)
_xr = list(_csv.DictReader(open(os.path.join(ROOT, "data", "naver_asks_daily_extra.csv"), encoding="utf-8-sig")))
_xr = [r for r in _xr if r["date"] == "2026-12-03"]
_xcols = list(dict.fromkeys(list(_xr[0].keys()) + ["second_dong","second_type","second_floor","excluded_listings","abnormal_low"]))
_xout=[]
for r in _xr:
    a=dict(r); a["excluded_listings"]=a["abnormal_low"]=""; _xout.append(a)
    b=dict(r); b["date"]="2026-12-05"; b["read_at"]="2026-12-05 15:00 KST"; b["excluded_listings"]="[]"; b["abnormal_low"]="false"; _xout.append(b)
with open(U.NAVER_X_CSV, "w", encoding="utf-8", newline="") as f:
    w=_csv.DictWriter(f, fieldnames=_xcols, extrasaction="ignore"); w.writeheader(); w.writerows(_xout)
U.NAVER59_CSV = os.path.join(U.DATA, "naver_asks_daily59.csv")
_w59 = {c: "" for c in _cols}
_w59.update({"date": "2026-12-05", "complex_id": "bp_onebailey", "header_count": "4", "lowest_ask_manwon": "300000", "lowest_dong": "109", "lowest_type": "80㎡ (전용59.96)", "lowest_floor": "중/20층",
             "count_at_lowest": "1", "second_price_manwon": "305000", "excluded_listings": "[]", "abnormal_low": "false", "source": "네이버부동산(fin.land)", "read_at": "2026-12-05 16:30 KST", "notes": "테스트용 59 일일"})
with open(U.NAVER59_CSV, "w", encoding="utf-8", newline="") as f:
    w = _csv.DictWriter(f, fieldnames=_cols, extrasaction="ignore"); w.writeheader(); w.writerow(_w59)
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
put("11590", 2025, 9, item("흑석리버파크자이", "흑석동", 84.94, 220000, 2025, 9, 6, 10))
put("11590", 2026, 8, item("흑석리버파크자이", "흑석동", 84.96, 240000, 2026, 8, 7, 1))
put("11590", 2026, 10, item("흑석리버파크자이", "흑석동", 84.94, 262500, 2026, 10, 3, 9))
put("11590", 2026, 8, item("래미안로이파크", "사당동", 84.98, 229000, 2026, 8, 10, 16))
put("11590", 2026, 11, item("래미안로이파크", "사당동", 84.98, 218000, 2026, 11, 19, 5))
put("11650", 2026, 9, item("반포자이", "반포동", 84.94, 400000, 2026, 9, 10, 2))
# 표본 적음: 목동7 32평 1건
put("11470", 2026, 8, item("목동신시가지7", "목동", 89.05, 305000, 2026, 8, 12, 6))
# 여러 단지 합산: 마포래미안푸르지오 1단지·4단지
put("11440", 2025, 3, item("마포래미안푸르지오1단지", "아현동", 84.59, 200000, 2025, 3, 3, 8))
put("11440", 2025, 4, item("마포래미안푸르지오4단지", "아현동", 84.39, 210000, 2025, 4, 4, 9))
put("11440", 2025, 5, item("마포래미안푸르지오4단지", "아현동", 84.39, 220000, 2025, 5, 5, 10))
# 59㎡대·한가람·강촌(가상): 59 밴드 55~62, 84 밴드와 겹치지 않아야 함
for (y_, m_, d_, pr_, fl_, cx_) in ((2025, 3, 5, 250000, 8, False), (2026, 6, 9, 290000, 12, False), (2026, 10, 2, 300000, 20, False), (2026, 10, 15, 999000, 7, True)):
    put("11650", y_, m_, item("래미안원베일리", "반포동", 59.96, pr_, y_, m_, d_, fl_, cx_))
put("11650", 2026, 10, item("래미안원베일리", "반포동", 49.5, 100000, 2026, 10, 3, 5))           # 59 밴드 밖(49.5)
put("11650", 2026, 10, item("래미안원베일리", "반포동", 62.5, 110000, 2026, 10, 4, 5))           # 59 밴드 밖(62.5)
put("11680", 2026, 10, item("은마", "대치동", 76.79, 150000, 2026, 10, 3, 5))                    # 은마는 59 없음
put("11170", 2026, 10, item("한가람", "이촌동", 84.89, 330000, 2026, 10, 12, 10))
put("11170", 2026, 11, item("한가람", "이촌동", 84.96, 345000, 2026, 11, 8, 15))
put("11170", 2026, 11, item("한가람", "이촌동", 59.88, 230000, 2026, 11, 9, 7))
put("11170", 2026, 11, item("한가람", "서빙고동", 84.89, 111222, 2026, 11, 9, 7))                # 다른 법정동 제외
put("11170", 2026, 10, item("강촌", "이촌동", 84.77, 310000, 2026, 10, 20, 9))
put("11170", 2026, 9, item("강촌", "이촌동", 84.85, 305000, 2026, 9, 20, 3))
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
ready=[k for k,v in N.items() if v]
check("네이버 일일 호가: 기존 27개 2일치, 흑석·사당은 12-05부터 1건", len(ready)==29 and all(len(N[k])==2 for k in ready if k not in ("dj_hs_riverxi","dj_sd_roypark")) and len(N.get("dj_hs_riverxi") or [])==1 and len(N.get("dj_sd_roypark") or [])==1)
check("네이버 meta(기준 시각·일수·규칙 시작일)", D["meta"]["naver_days"]==2 and D["meta"]["naver_last_date"]=="2026-12-05" and D["meta"]["naver_last_read"].endswith("KST") and D["meta"].get("naver_rule_from")=="2026-12-05")
check("네이버 전일 대비 계산 자료(선경 37억→35억)", [x["p"] for x in N["dc_sunkyung"]]==[370000, 350000])
check("규칙 적용 첫날·오늘 최저보다 싼 제외가 있으면 기준 변경(선경)", N["dc_sunkyung"][-1].get("basis") is True and N["dc_sunkyung"][-1].get("rule") is True and (N["dc_sunkyung"][-1].get("excl") or [])[0]["price_manwon"] < N["dc_sunkyung"][-1]["p"])
check("같은 가격이면 기준 변경이 아님(은마 최저 동일)", N["dc_eunma"][-1].get("basis") is not True and N["dc_eunma"][0]["p"]==N["dc_eunma"][-1]["p"])
# 여의도 시범은 12-03만 5천만 원 올려 두어 가격이 바뀌지만 제외가 없음 → 실제 등락
check("규칙 적용 첫날이어도 제외가 없으면 실제 등락(시범)", N["yd_sibum"][-1].get("rule") is True and N["yd_sibum"][0]["p"]!=N["yd_sibum"][-1]["p"] and N["yd_sibum"][-1].get("basis") is not True and not (N["yd_sibum"][-1].get("excl") or []))
check("제외가 오늘 최저보다 싸면 최저에 영향", U.exclusions_affect_lowest(488000, [{"price_manwon": 470000}]) is True)
check("제외가 오늘 최저와 같거나 더 비싸면 최저에 영향 없음(원베일리형)", U.exclusions_affect_lowest(488000, [{"price_manwon": 490000}, {"price_manwon": 510000}]) is False)
check("제외가 없으면 최저에 영향 없음", U.exclusions_affect_lowest(440000, []) is False)
check("실거주 가능 매물이 없고 제외만 있으면 영향 있음", U.exclusions_affect_lowest(None, [{"price_manwon": 400000}]) is True)
check("은마: 세안고 등 2건 제외·이상 저가 기록", len(N["dc_eunma"][-1].get("excl") or [])==2 and N["dc_eunma"][-1].get("abn",{}).get("flag") and N["dc_eunma"][-1]["p2"]==330000)
check("상도 2단지 네이버 값 있음", all(N[k][-1]["p"] and N[k][-1]["n"] for k in ("dj_nobility", "dj_parkxi")))
check("흑석·사당: 실거래와 12-05 호가 둘 다 있음", C["dj_hs_riverxi"]["deals"] and C["dj_sd_roypark"]["deals"] and N["dj_hs_riverxi"] and N["dj_sd_roypark"])
check("참고 읽기는 naver_extra로만(본 시리즈와 분리)", set(C["bp_sbp2"]["naver_extra"]) == {"extra_92"} and N["bp_sbp2"][-1]["p"] == 440000
      and set(C["md_7"]["naver_extra"]) == {"extra_supply_88_91"})
_pend={"js_finetop","js_olympic","ys_sb_sindonga","dj_hs_centrevil1","dj_hs_centrevil2","dj_hs_riverheim","js_olympic_family"}
_new1210={"js_parkrio","bd_sb_hanyang","bd_sb_hanshin","bd_sb_woosung","bd_sb_hyundai","ys_centerforet","ys_epyeon","gc_sur","md_14"}  # 12-10 추가 9곳
check("네이버 링크: 49곳 전부 필터된 fin.land URL(12-07 추가 6곳·12-10 추가 9곳 포함)", all((c.get("naver_url") or "").startswith("https://fin.land.naver.com/") for c in D["complexes"]) and all("layer=" in c["naver_url"] for c in D["complexes"] if c["id"] in _new1210) and all("layer=" in c["naver_url"] for c in D["complexes"] if c["id"] in _pend))
# ---- 한가람·강촌, 59㎡대 보기 ----
check("대표단지 54곳(12-14 새 5곳 포함; 12-10 파크리오·분당 시범 4곳·용산 센터포레·용산 e편한세상 추가) · 한가람·강촌은 용산·성동 · 파크리오는 잠실, 시범단지 4곳은 분당", len(D["complexes"])==54 and C["js_parkrio"]["region"]=="잠실" and all(C[i]["region"]=="분당" and not C[i].get("suggested") for i in ("bd_sb_hanyang","bd_sb_hanshin","bd_sb_woosung","bd_sb_hyundai")) and C["ys_centerforet"]["region"]=="용산·성동" and C["ys_epyeon"]["region"]=="용산·성동" and C["gc_sur"]["region"]=="과천" and C["gc_sur"]["umd"]=="원문동·별양동" and C["md_14"]["region"]=="목동" and C["sg_bd_parkview"]["region"]=="수도권(제안)" and C["ys_hangaram"]["region"]=="용산·성동" and C["ys_gangchon"]["region"]=="용산·성동")

# ---- 해제(cancelled) 거래는 모든 계산에서 제외 ----
_dl = [{"d":"2026-10-23","p":377700,"f":5,"a":76.5,"x":1,"xd":"2026-11-11","g":"중개거래","dong":"","n":"주공아파트 5단지","r":""},
       {"d":"2026-10-23","p":377700,"f":14,"a":76.5,"x":0,"xd":"","g":"중개거래","dong":"","n":"주공아파트 5단지","r":""},
       {"d":"2026-10-21","p":372700,"f":15,"a":76.5,"x":0,"xd":"","g":"중개거래","dong":"","n":"주공아파트 5단지","r":""},
       {"d":"2026-10-25","p":999999,"f":9,"a":76.5,"x":1,"xd":"2026-11-02","g":"중개거래","dong":"","n":"주공아파트 5단지","r":""}]
_ser, _valid, _all, _dups = U.make_series(_dl, "2026-10")
check("해제 거래는 유효 목록·월 중위·통계에서 빠짐(잠실주공5 10/23 37.77억 해제 사례)",
      len(_valid) == 2 and _ser["stats"]["n"] == 2 and _ser["stats"]["n_cancel"] == 2 and all(not d["x"] for d in _valid)
      and _ser["monthly"] == [["2026-10", 375200, 2]] and _ser["stats"]["recent3_median"] == 375200 and _ser["stats"]["last"] == "2026-10-23")
check("해제 거래는 목록에는 남고 x=1·해제일이 붙음", sum(1 for d in _ser["deals"] if d[4]) == 2 and any(d[0]=="2026-10-23" and d[2]==5 and d[4]==1 and d[5]=="2026-11-11" for d in _ser["deals"]))
_prod = os.path.join(ROOT, "data", "complexes_data.json")
if os.path.exists(_prod):
    _pc = {c["id"]: c for c in json.load(open(_prod, encoding="utf-8"))["complexes"]}
    _j5 = _pc["js_jugong5"]
    _d23 = [d for d in _j5["deals"] if d[0]=="2026-10-23" and d[1]==377700]
    _canc = [d for d in _d23 if d[4]]
    _mon = [m for m in _j5["monthly"] if m[0]=="2026-10"][0]
    _nvalid_oct = sum(1 for d in _j5["deals"] if d[0].startswith("2026-10") and not d[4])
    check("실데이터: 잠실주공5 2026-10-23 37.77억(5층) 해제 11/11 → 해제 표시, 10월 유효 건수·중위에서 제외", len(_canc)==1 and _canc[0][2]==5 and _canc[0][5]=="2026-11-11" and _mon[2]==_nvalid_oct)
    _allc = [(c["id"], d) for c in _pc.values() for d in c["deals"] if d[4]]
    check("실데이터: 모든 단지에서 해제 거래는 월 중위 건수·stats.n에 안 들어감", all(sum(1 for d in c["deals"] if not d[4])==c["stats"]["n"] and sum(m[2] for m in c["monthly"])==c["stats"]["n"] for c in _pc.values()) and len(_allc) > 0)
    _ok59 = all((c.get("s59") is None) or (sum(1 for d in c["s59"]["deals"] if not d[4])==c["s59"]["stats"]["n"] and sum(m[2] for m in c["s59"]["monthly"])==c["s59"]["stats"]["n"]) for c in _pc.values())
    check("실데이터: 59 보기에서도 해제 거래는 제외", _ok59)
    # ---- 새 단지: 대치미도·잠실 트리지움 ----
    _cfg = {c["id"]: c for c in json.load(open(os.path.join(ROOT, "complexes_config.json"), encoding="utf-8"))["complexes"]}
    _m, _t = _cfg["dc_mido"], _cfg["js_trigium"]
    check("대치미도 설정: 강남구 대치동 11680, 한보미도맨션1·2, 전용 84~85.99", _m["lawd_cd"]=="11680" and _m["umd"]=="대치동" and {"한보미도맨션1","한보미도맨션2"} <= set(_m["apt_names"]) and (_m["area_min"],_m["area_max"])==(84,85.99) and _m["region"]=="대치·개포")
    check("트리지움 설정: 송파구 잠실동 11710, 트리지움, 전용 84~85.99", _t["lawd_cd"]=="11710" and _t["umd"]=="잠실동" and _t["apt_names"]==["트리지움"] and (_t["area_min"],_t["area_max"])==(84,85.99) and _t["region"]=="잠실")
    _mi, _tr = _pc["dc_mido"], _pc["js_trigium"]
    check("대치미도 매칭: 84.48(미도1)·84.96(미도2)만, 59 없음(s59 None), 차수별 parts 2개", _mi["stats"]["n"]>50 and {d[3] for d in _mi["deals"]} <= {84.48, 84.96} and len(_mi["parts"])==2 and _mi["s59"] is None)
    check("트리지움 매칭: 84.83·84.95·84.97, 59는 전용 59.88만", _tr["stats"]["n"]>200 and {d[3] for d in _tr["deals"]} <= {84.83, 84.95, 84.97} and _tr["s59"] and [a for a,_ in _tr["s59"]["sizes"]]==[59.88])

    _cfg = {c["id"]: c for c in json.load(open(os.path.join(ROOT, "complexes_config.json"), encoding="utf-8"))["complexes"]}
    check("센트레빌 1·2차는 국토부 이름이 달라 섞이지 않음", "흑석한강센트레빌Ⅱ" not in _cfg["dj_hs_centrevil1"]["apt_names"] and "흑석한강센트레빌" in _cfg["dj_hs_centrevil1"]["apt_names"] and "흑석한강센트레빌Ⅱ" in _cfg["dj_hs_centrevil2"]["apt_names"])
    _c1,_c2,_rh=_pc["dj_hs_centrevil1"],_pc["dj_hs_centrevil2"],_pc["dj_hs_riverheim"]
    check("센트레빌 1차 매칭: 흑석동 84.84·84.89·84.91, 59는 59.95", _c1["umd"]=="흑석동" and {d[3] for d in _c1["deals"]}<={84.84,84.89,84.91} and _c1["stats"]["n"]==110 and _c1["s59"] and [a for a,_ in _c1["s59"]["sizes"]]==[59.95])
    check("센트레빌 2차 매칭: 흑석동 84.95–84.99, 59는 59.95·59.97, 1차와 단지명 안 겹침", _c2["umd"]=="흑석동" and {d[3] for d in _c2["deals"]}<={84.95,84.97,84.98,84.99} and _c2["stats"]["n"]==140 and {d[8] for d in _c2["deals"]}=={"흑석한강센트레빌Ⅱ"} and [a for a,_ in _c2["s59"]["sizes"]]==[59.95,59.97])
    check("아크로리버하임 매칭: 흑석동 84.75·84.91·84.92, 59는 59.58·59.92", _rh["umd"]=="흑석동" and {d[3] for d in _rh["deals"]}<={84.75,84.91,84.92} and _rh["stats"]["n"]>=140 and [a for a,_ in _rh["s59"]["sizes"]]==[59.58,59.92])
    _ft,_ol,_sd=_pc["js_finetop"],_pc["js_olympic"],_pc["ys_sb_sindonga"]
    check("래미안파인탑(84 대체 87㎡): 송파동 87.01·87.05만, area_verified=false", _ft["umd"]=="송파동" and {d[3] for d in _ft["deals"]}<={87.01,87.05} and _ft["stats"]["n"]==49 and _cfg["js_finetop"]["area_verified"] is False)
    _f59=_ft.get("s59")
    check("래미안파인탑 59 자리(2026-12-24 사용자 요청): 59가 없어 전용 64.66·64.99㎡를 대신 사용, 범위 64–64.99, 라벨 '전용 64.66·64.99㎡(59 대체)', 다른 평형 섞이지 않음", bool(_f59) and _f59["area"]==[64.0,64.99] and [a for a,_ in _f59["sizes"]]==[64.66,64.99] and _f59["label"]=="전용 64.66·64.99㎡(59 대체)" and all(64 <= d[3] <= 64.99 for d in _f59["deals"]) and _cfg["js_finetop"].get("area59_min")==64)
    check("올림픽선수기자촌(84 대체 83.06): 방이동 1·2·3단지 합산, 83.06만, 59 없음, parts 3개", _ol["umd"]=="방이동" and {d[3] for d in _ol["deals"]}=={83.06} and _ol["stats"]["n"]==305 and _ol["s59"] is None and len(_ol["parts"])==3)
    check("서빙고 신동아(84 대체 95.66): 서빙고동만, 보광동 신동아1 제외, 59 없음", _sd["umd"]=="서빙고동" and {d[3] for d in _sd["deals"]}=={95.66} and _sd["stats"]["n"]==38 and _sd["s59"] is None and all(d[8]=="신동아" for d in _sd["deals"]))
    _of=_pc["js_olympic_family"]
    check("올림픽훼밀리타운(610): 문정동 84.7·84.75만, 59 없음, region 잠실, 단지명 올림픽훼밀리타운만", _of["umd"]=="문정동" and {d[3] for d in _of["deals"]}<={84.7,84.75} and _of["stats"]["n"]==308 and _of["s59"] is None and _of["region"]=="잠실" and all(d[8]=="올림픽훼밀리타운" for d in _of["deals"]))
hg, gc = C["ys_hangaram"], C["ys_gangchon"]
check("한가람 84: 이촌동만(서빙고동 제외)·84~85.99만", len(hg["deals"])==2 and all(84 <= d[3] <= 85.99 for d in hg["deals"]) and all(d[1]!=111222 for d in hg["deals"]))
check("강촌 84: 2건 · 호가 없음(픽스처 CSV에 없음)", len(gc["deals"])==2 and not gc["naver"])
ob = C["bp_onebailey"]; so = ob["s59"]
check("원베일리 s59: 55~62만(49.5·62.5 제외), 해제 거래는 목록에만", so and all(55 <= d[3] <= 62 for d in so["deals"]) and len(so["deals"])==4 and sum(1 for d in so["deals"] if d[4])==1)
check("원베일리 84 시리즈는 59 거래와 섞이지 않음", len(ob["deals"])==2 and all(84 <= d[3] <= 85.99 for d in ob["deals"]))
check("59 해제 거래(999000)는 월 중위·통계에서 제외", all(m[1] < 999000 for m in so["monthly"]) and so["stats"]["last"]=="2026-10-02")
check("한가람 s59: 59.88 1건", C["ys_hangaram"]["s59"] and len(C["ys_hangaram"]["s59"]["deals"])==1 and C["ys_hangaram"]["s59"]["sizes"]==[[59.88, 1]])
check("59 거래 없는 단지(은마·강촌)는 s59 없음", C["dc_eunma"].get("s59") is None and C["ys_gangchon"].get("s59") is None)
check("59 일일 호가: 원베일리 s59.naver 1행·메타 59 기준일", so["naver"] and so["naver"][-1]["p"]==300000 and D["meta"]["naver59_last_date"]=="2026-12-05" and D["meta"]["naver59_rows"]==1)
check("59 호가 출처는 매일·실거래는 매주", "매일" in D["meta"]["naver59_source"] and "매주" in D["meta"]["naver59_source"] and "주 1회" not in D["meta"]["naver59_source"])
check("59 호가가 84 호가·meta.naver_days를 바꾸지 않음", all(r["d"] != "2026-12-05" or r["p"] != 300000 for r in ob["naver"]) and D["meta"]["naver_last_date"]=="2026-12-05")
check("메모는 최신 행에만 포함(용량)", all((len(v)==1 or "note" not in v[0]) and "note" in v[-1] for v in N.values() if v))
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
