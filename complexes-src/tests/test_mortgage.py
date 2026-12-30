"""근저당 설정 가능 매물(seller_mortgage, 2026-12-14) 데이터 경로 검사: ingest 검증·CSV 호환·빌드 파싱·읽기 지침·12/13 반영.
임시 폴더에서만 쓰기(실제 data/는 읽기만). 사용: python3 tests/test_mortgage.py"""
import copy, csv, io, json, os, re, shutil, sys, tempfile, contextlib
from datetime import datetime
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import ingest_naver as I, update_complexes as U, make_daily_work as W
ok = []
def check(n, c, extra=""): ok.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + (" " + str(extra) if extra else ""))
tmp = tempfile.mkdtemp(prefix="mgtest_")
I.DATA = tmp; I.CSV_MAIN = os.path.join(tmp, "naver_asks_daily.csv"); I.CSV_EXTRA = os.path.join(tmp, "naver_asks_daily_extra.csv")
I.DEALS_JSON = os.path.join(tmp, "none.json")          # 최근 실거래 비교 없음
I.now_kst = lambda: datetime(2026, 12, 14, 23, 0)
T = {"targets": [{"complex_id": "t_a", "name": "가", "naver_id": "1", "filtered_url": "u", "extra_reads": [{"key": "ex1", "label": "참고", "filtered_url": "u2", "types": ["x"]}]},
                 {"complex_id": "t_b", "name": "나", "naver_id": "2", "filtered_url": "u"}]}
tp = os.path.join(tmp, "targets.json"); json.dump(T, open(tp, "w", encoding="utf-8")); I.TARGETS = tp
DATE = "2026-12-14"
def rd(cid, p=450000, **kw):
    r = {"complex_id": cid, "header_count": 10, "lowest_ask_manwon": p, "lowest_dong": "101", "lowest_type": "84㎡", "lowest_floor": "중/10층", "count_at_lowest": 1,
         "second_price_manwon": p + 3000, "second_dong": "102", "second_type": "84㎡", "second_floor": "고/10층", "excluded_listings": [], "abnormal_low": False,
         "read_at": DATE + " 10:30 KST", "notes": "t"}
    r.update(kw); return r
def day(*reads): return {"date": DATE, "reads": list(reads)}
def run(d, *extra):
    p = os.path.join(tmp, "d.json"); json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): rc = I.main([p, "--no-build", "--dry-run" if "--dry" in extra else "--no-build"] + [e for e in extra if e != "--dry"])
    return rc, buf.getvalue()
def rows(p): return list(csv.DictReader(open(p, encoding="utf-8-sig"))) if os.path.exists(p) else []
MG1 = {"price_manwon": 442000, "loan_limit": "6억", "note": "근저당 6억 가능 (104동 고/12층)"}
# 1) 정상: 가격·한도 있음 + 한도 생략(기본 문구) + 참고 읽기
d = day(rd("t_a", seller_mortgage=MG1, extras={"ex1": rd("t_a", 440000, seller_mortgage={"price_manwon": None, "note": "근저당가능한 매매도있음"})}), rd("t_b"))
for r in d["reads"]:
    r.pop("complex_id", None) if False else None
d["reads"][0]["extras"]["ex1"].pop("complex_id")
rc, out = run(d)
R = rows(I.CSV_MAIN); X = rows(I.CSV_EXTRA)
check("정상: rc 0 · CSV 열에 seller_mortgage 있음(맨 끝)", rc == 0 and I.COLS[-1] == "seller_mortgage" and I.XCOLS[-1] == "seller_mortgage" and list(R[0].keys()) == I.COLS, out[-200:])
mgA = json.loads(R[0]["seller_mortgage"]) if R and R[0]["seller_mortgage"] else None
check("정상: 가격·한도·원문이 JSON 칸에 그대로", mgA == MG1, mgA)
check("없는 단지(t_b)는 빈 칸", R[1]["seller_mortgage"] == "")
mgX = json.loads(X[0]["seller_mortgage"]) if X and X[0]["seller_mortgage"] else None
check("참고 읽기 근저당: 가격 null · 한도 비면 '금액 미기재(협의)'", mgX == {"price_manwon": None, "loan_limit": "금액 미기재(협의)", "note": "근저당가능한 매매도있음"}, mgX)
# 2) 거부 사례
def bad(name, mg, want, **kw):
    dd = day(rd("t_a", seller_mortgage=mg, **kw), rd("t_b"))
    s0 = (open(I.CSV_MAIN, "rb").read() if os.path.exists(I.CSV_MAIN) else None)
    rc, out = run(dd, "--replace")
    check("거부: " + name, rc == 2 and want in out, out.strip()[-160:])
bad("억 단위로 적은 가격(44.2)", {"price_manwon": 44.2 if False else 44, "loan_limit": "6억", "note": "x"}, "범위")
bad("원문 근거(note) 없음", {"price_manwon": 442000, "loan_limit": "6억"}, "note")
bad("알 수 없는 칸", {"price_manwon": 442000, "note": "x", "amount": 1}, "알 수 없는 칸")
bad("객체가 아님(숫자)", 5, "객체")
dd = day(rd("t_a", header_count=0, lowest_ask_manwon=None, lowest_dong=None, lowest_type=None, lowest_floor=None, count_at_lowest=None, second_price_manwon=None, second_dong=None, second_type=None, second_floor=None, seller_mortgage=MG1), rd("t_b"))
rc, out = run(dd, "--replace"); check("거부: 매물 0건인데 근저당 매물", rc == 2 and "0건" in out, out.strip()[-120:])
check("거부 후에도 CSV 그대로(추가 전용·쓰기 없음)", len(rows(I.CSV_MAIN)) == 2 and json.loads(rows(I.CSV_MAIN)[0]["seller_mortgage"]) == MG1)
# 3) 최저가보다 낮은 근저당 매물 → 경고만
dd = day(rd("t_a", seller_mortgage={"price_manwon": 440000, "loan_limit": "최대 10억", "note": "x"}), rd("t_b"))
rc, out = run(dd, "--replace")
check("경고: 근저당 매물가가 실거주 최저가보다 낮으면 경고만(통과)", rc == 0 and "보다 낮음" in out, out.strip()[-160:])
# 4) 키 없음/null/false는 그냥 없음
dd = day(rd("t_a", seller_mortgage=None), rd("t_b", seller_mortgage=False))
rc, out = run(dd, "--replace"); R = rows(I.CSV_MAIN)
check("null·false → 빈 칸, 통과", rc == 0 and all(r["seller_mortgage"] == "" for r in R))
# 5) 예전 CSV(칸 없음) 호환
old = os.path.join(tmp, "old.csv"); cols_old = I.COLS[:-1]
with open(old, "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, lineterminator="\n"); w.writerow(cols_old); w.writerow(["2026-12-13", "t_a", "10", "450000", "101", "84㎡", "중/10层".replace("层", "층"), "1", "453000", "", "", "", "[]", "false", "s", "2026-12-13 10:00 KST", "n"])
I.ensure_cols(old, I.COLS); ro = rows(old)
check("예전 CSV: 열을 덧붙여도 기존 값 그대로·새 칸은 빈 칸", len(ro) == 1 and ro[0]["lowest_ask_manwon"] == "450000" and ro[0]["seller_mortgage"] == "" and list(ro[0].keys()) == I.COLS)
# 6) 빌드 파서(update_complexes.read_naver): 예전 CSV·새 칸 모두
os.makedirs(os.path.join(tmp, "d1"), exist_ok=True)
U.NAVER_X_CSV = os.path.join(tmp, "nope.csv")
m_old = U.read_naver({"t_a"}, main_csv=old)[0]["t_a"][0]
check("빌드: 예전 CSV 행에는 mg 키가 없음", "mg" not in m_old and m_old["p"] == 450000)
rows_new = rows(I.CSV_MAIN)
dd = day(rd("t_a", seller_mortgage=MG1), rd("t_b")); run(dd, "--replace")
m_new = U.read_naver({"t_a", "t_b"}, main_csv=I.CSV_MAIN)[0]
check("빌드: 새 칸 → mg {p, lim, note}", m_new["t_a"][0]["mg"] == {"p": 442000, "lim": "6억", "note": MG1["note"]} and "mg" not in m_new["t_b"][0], m_new["t_a"][0].get("mg"))
check("빌드: 근저당 칸이 실거주 최저가·제외 계산을 바꾸지 않음", m_new["t_a"][0]["p"] == 450000 and m_new["t_a"][0]["excl"] == [] and m_new["t_a"][0]["abn"] is None)
# 7) 읽기 지침(READ_INSTRUCTIONS) + 합치기 스크립트
T0 = json.load(open(os.path.join(ROOT, "naver_targets.json"), encoding="utf-8"))
jobs, _ = W.jobs_from_targets(T0); batches = W.split(jobs)
txt = W.instructions("2026-12-14", batches)
need = ["seller_mortgage", "근저당 가능", "근저당 설정 가능", "집주인 근저당", "매도인 근저당", "매도인대출", "금액 미기재(협의)", "price_manwon", "loan_limit", "NOT an exclusion", "work_1214"]
miss = [k for k in need if k not in txt]
check("READ_INSTRUCTIONS: 근저당 수집 규칙(트리거 문구·필드·금액 미기재·제외 아님)이 들어 있음", not miss, miss)
check("READ_INSTRUCTIONS: 숫자를 지어내지 않는다는 규칙 + 출력 예시에 seller_mortgage", "Never invent or infer an amount" in txt and re.search(r'"seller_mortgage": \{"price_manwon"', txt))
check("READ_INSTRUCTIONS: 기존 규칙(현금청산·입주권 없음 제외, 근저당 가능은 제외 조건 아님) 그대로", "현금청산" in txt and "NOT conditions" in txt and "근저당 가능" in txt.split("NOT conditions")[1].split("\n")[0])
check("작업 목록은 90건(84 53 + 59 37; 2026-12-27 호가 제외 3슬롯 빠짐, 2026-12-30 유사 평형 4곳 추가)", len(jobs) == 90 and sum(j["size"] == 84 for j in jobs) == 53)
check("merge 스크립트는 읽기 객체를 그대로 옮김(size만 뺌) → seller_mortgage 보존", "def clean(x): return {{k:v for k,v in x.items() if k!='size'}}" in W.MERGE or "k!='size'" in W.MERGE)
# 6b) 2026-12-15 기준 방어 검사: note에 세안고·전세·월세/임대 안고·임대차 승계·근저당/대출 승계가 있으면 seller_mortgage만 버리고 행은 유지, 경고
BADN = ["근저당가능한 매매도있음, 세안고가능한 매매도있음", "전세안고가능한 매매도있음,근저당10억가능", "입주 또는 세안고 주인근저당가능",
        "전세끼고 근저당가능", "월세안고 근저당가능", "임대 안고 근저당가능", "임대차 승계 근저당가능", "근저당 승계 가능", "대출 승계", "근저당 안고 매수"]
GOODN = ["주인근저당가능", "집주인 근저당 10억 가능", "매도인 근저당 대출 가능", "매도자대출가능", "근저당설정가능", "잔금근저당협의가능", "근저당 많이 안아줌", "조합원 승계 근저당가능"]
check("방어: 제외 문구 판별(세안고·전세·안고·승계)", all(I.mortgage_reject_reason(n) for n in BADN) and not any(I.mortgage_reject_reason(n) for n in GOODN),
      [n for n in BADN if not I.mortgage_reject_reason(n)] + [n for n in GOODN if I.mortgage_reject_reason(n)])
for n in BADN[:3] + ["근저당 승계"]:
    dd = day(rd("t_a", seller_mortgage={"price_manwon": 442000, "loan_limit": "금액 미기재(협의)", "note": n}), rd("t_b"))
    rc, out = run(dd, "--replace")
    R = rows(I.CSV_MAIN)
    ra = [r for r in R if r["complex_id"] == "t_a"]
    check("방어: note '%s' → 통과하되 seller_mortgage 비움·행 유지·경고" % n, rc == 0 and len(R) == 2 and ra and ra[0]["seller_mortgage"] == "" and ra[0]["lowest_ask_manwon"] == "450000" and "seller_mortgage 버림" in out, (rc, len(R)))
dd = day(rd("t_a", seller_mortgage={"price_manwon": 442000, "loan_limit": "금액 미기재(협의)", "note": "근저당가능한 매매도있음,세안고가능한 매매도있음"},
            extras={"ex1": rd("t_a", 440000, seller_mortgage={"price_manwon": None, "note": "전세안고가능한 매매도있음, 근저당가능한 매매도있음"})}), rd("t_b"))
dd["reads"][0]["extras"]["ex1"].pop("complex_id")
rc, out = run(dd, "--replace"); X = rows(I.CSV_EXTRA)
check("방어: 참고 읽기(extras)의 seller_mortgage도 같은 기준으로 버림", rc == 0 and X and all(r["seller_mortgage"] == "" for r in X) and out.count("seller_mortgage 버림") >= 2, out[-200:])
dd = day(rd("t_a", seller_mortgage={"price_manwon": 460000, "loan_limit": "금액 미기재(협의)", "note": "111동 46억 카드: 급매 집주인 근저당 가능 입주협의 가능"}), rd("t_b"))
rc, out = run(dd, "--replace"); R = rows(I.CSV_MAIN)
check("방어: 집주인 근저당 문구는 그대로 저장", rc == 0 and json.loads([r for r in R if r["complex_id"] == "t_a"][0]["seller_mortgage"])["price_manwon"] == 460000 and "버림" not in out)

# 7b) 읽기 규칙 11번: 2026-12-15 기준(집주인 대출 형태만)
need2 = ["집주인대출 형태여야만 해", "주인근저당가능", "매도자대출", "잔금근저당협의", "근저당 많이 안아줌", "입주 또는 세안고", "근저당 승계", "대출 승계", "근저당 안고 매수", "unclear -> do not record", "record that other card instead"]
miss2 = [k for k in need2 if k not in txt]
check("READ_INSTRUCTIONS 11번: 집주인 대출 형태만·세안고/전세안고/승계 제외·애매하면 기록 안 함", not miss2, miss2)
w15 = os.path.join(ROOT, "data", "work_1215", "READ_INSTRUCTIONS.md")
if os.path.exists(w15):
    t15 = open(w15, encoding="utf-8").read()
    check("오늘 폴더 work_1215/READ_INSTRUCTIONS.md도 같은 11번 규칙", all(k in t15 for k in need2) and "2026-12-15" in t15)

# 8) 2026-12-13·12-14 실제 데이터: 12-15 기준으로 다시 거른 결과
def mg_of(path):
    out = {}
    for x in json.load(open(path, encoding="utf-8"))["reads"]:
        if x.get("seller_mortgage"): out[(x["complex_id"], None)] = x["seller_mortgage"]
        for k, e in (x.get("extras") or {}).items():
            if e.get("seller_mortgage"): out[(x["complex_id"], k)] = e["seller_mortgage"]
    return out
DD = os.path.join(ROOT, "data")
m13_84 = mg_of(os.path.join(DD, "naver_daily", "2026-12-13.json")); m13_59 = mg_of(os.path.join(DD, "naver_daily59", "2026-12-13.json"))
m14_84 = mg_of(os.path.join(DD, "naver_daily", "2026-12-14.json")); m14_59 = mg_of(os.path.join(DD, "naver_daily59", "2026-12-14.json"))
check("12/13: 세안고 문구가 섞인 기록은 비움 → 84는 시범삼성한신 1곳만, 59·참고는 없음", set(m13_84) == {("bd_sb_hanshin", None)} and not m13_59, (sorted(map(str, m13_84)), sorted(map(str, m13_59))))
check("12/14 84: 통과 단지 9곳(원베일리·삼호가든·은마·리센츠·시범한양·시범삼성한신·한가람·과천슈르·아시아선수촌), 반포자이 제외",
      {c for c, k in m14_84 if k is None} == {"bp_onebailey", "bp_sbp2", "dc_eunma", "js_ricenz", "bd_sb_hanyang", "bd_sb_hanshin", "ys_hangaram", "gc_sur", "js_asia"}, (sorted(map(str, m14_84))))
check("12/14 59: 파크리오·시범삼성한신만(원베일리·반포자이·과천슈르 제외)", {c for c, k in m14_59} == {"js_parkrio", "bd_sb_hanshin"}, (sorted(map(str, m14_59))))
eu = m14_84.get(("dc_eunma", None))
check("12/14 은마: 전세안고 섞인 28동 30.88억 대신 10동 30.9억 '집주인 근저당 10억 가능' → 309000·한도 10억", eu and eu["price_manwon"] == 309000 and eu["loan_limit"] == "10억" and "집주인 근저당 10억 가능" in eu["note"], eu)
sx = m14_84.get(("bp_sbp2", "extra_92"))
check("12/14 삼호가든 참고(92㎡): 통과 카드 109동 44.2억 유지, note는 그 카드 문구만", sx and sx["price_manwon"] == 442000 and not I.mortgage_reject_reason(sx["note"]), sx)
allm = list(m13_84.values()) + list(m13_59.values()) + list(m14_84.values()) + list(m14_59.values())
check("저장된 모든 근저당 기록의 note가 방어 기준을 통과", all(not I.mortgage_reject_reason(v["note"]) for v in allm), [v["note"] for v in allm if I.mortgage_reject_reason(v["note"])])
D84 = json.load(open(os.path.join(DD, "naver_daily", "2026-12-13.json"), encoding="utf-8"))["reads"]
check("12/13: 근저당 정리가 실거주 최저가·제외를 바꾸지 않음(원베일리 479500, 제외 1건)", {r["complex_id"]: r for r in D84}["bp_onebailey"]["lowest_ask_manwon"] == 479500 and len({r["complex_id"]: r for r in D84}["bp_onebailey"]["excluded_listings"]) == 1)
# CSV와 JSON이 같은 근저당 값을 갖는지
def csv_mg(fn, extra=False):
    out = {}
    for r in rows(os.path.join(DD, fn)):
        if r.get("seller_mortgage"): out[(r["date"], r["complex_id"], r.get("extra_key") if extra else None)] = json.loads(r["seller_mortgage"])
    return out
cm, c59, cx = csv_mg("naver_asks_daily.csv"), csv_mg("naver_asks_daily59.csv"), csv_mg("naver_asks_daily_extra.csv", True)
def js(m, d): return {(d, c, k): v for (c, k), v in m.items()}
check("CSV 84 = JSON 84 (12/13·12/14)", cm == {**js(m13_84, "2026-12-13"), **js({k: v for k, v in m14_84.items() if k[1] is None}, "2026-12-14")} and all(k[2] is None for k in cm), (len(cm), sorted(cm)))
check("CSV 59 = JSON 59", c59 == {**js(m13_59, "2026-12-13"), **js(m14_59, "2026-12-14")}, sorted(c59))
check("CSV 참고 = JSON 참고(12/14 삼호가든 1건)", list(cx) == [("2026-12-14", "bp_sbp2", "extra_92")], sorted(cx))
check("CSV 근저당 칸도 방어 기준 통과", all(not I.mortgage_reject_reason(v["note"]) for v in list(cm.values()) + list(c59.values()) + list(cx.values())))
for fn in ("naver_asks_daily.csv", "naver_asks_daily_extra.csv", "naver_asks_daily59.csv"):
    check("BOM 없음(저장소 형식): " + fn, not open(os.path.join(DD, fn), "rb").read(3) == b"\xef\xbb\xbf")
H = open(os.path.join(ROOT, "complexes.html"), encoding="utf-8").read()
meta = json.loads(re.search(r'<script[^>]*id="cx-data"[^>]*>(.*?)</script>', H, re.S).group(1))["meta"]
latest = max(f[:-5] for f in os.listdir(os.path.join(DD, "naver_daily")) if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.json", f))
check("빌드 스탬프 = 저장된 최신 일일 호가 날짜(%s)" % latest, meta["naver_last_date"] == latest, (meta["naver_last_date"], latest))
check("complexes.html에 BOM 없음", not open(os.path.join(ROOT, "complexes.html"), "rb").read(3) == b"\xef\xbb\xbf")

shutil.rmtree(tmp, ignore_errors=True)
print("RESULT %d / %d" % (sum(1 for _, c in ok if c), len(ok)))
sys.exit(0 if all(c for _, c in ok) else 1)
