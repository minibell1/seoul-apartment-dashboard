#!/usr/bin/env python3
"""2026-12-13 읽기 중 실제로 '근저당 가능' 문구가 적힌 단지만 seller_mortgage로 옮긴다(2026-12-14 추가 기능).
사실 그대로만: 가격은 문구에 숫자가 있을 때만(없으면 null), 한도는 문구에 금액이 없어서 모두 '금액 미기재(협의)'.
날짜별 JSON 원본(naver_daily/·naver_daily59/·work_1213/out_*.json)과 일일 CSV 3개(84·59·참고)에 같은 값을 넣는다.
사용: cd complexes && python3 data/work_1213/mortgage_backfill_1213.py [--dry-run]"""
import json, os, sys, csv
HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, HERE)
import ingest_naver as I
NONE = "금액 미기재(협의)"
def mg(price, note): return {"price_manwon": price, "loan_limit": NONE, "note": note}
M84 = {
 "bp_onebailey": mg(None, "최저 카드(112동 중/33층 47억9,500) 설명: '근저당가능한 매매도있음, 세안고가능한 매매도있음' — 근저당 가능 매매의 가격·한도는 적혀 있지 않음"),
 "bp_sbp2": mg(None, "44억 카드(103동 중/12층) 설명: '근저당가능한 매매도있음, 세안고가능한 매매도있음' — 근저당 가능 매매의 가격·한도는 적혀 있지 않음"),
 "bp_banpoxi": mg(None, "40억7,000 카드(138동 116C 중/28층) 설명: '근저당가능한 매매도있음, 세안고가능한 매매도있음' — 근저당 가능 매매의 가격·한도는 적혀 있지 않음"),
 "bd_sb_hanshin": mg(None, "최저가(21억) 그룹 카드 멤버 문구에 '근저당가능' 표기 — 어느 매물인지·가격·한도는 적혀 있지 않음"),
}
M59 = {
 "bp_onebailey": mg(None, "최저 카드(117동 중/33층 39억9,900) 설명: '근저당가능한 매매도있음, 세안고가능한 매매도있음' — 근저당 가능 매매의 가격·한도는 적혀 있지 않음"),
 "bp_banpoxi": mg(None, "33억6,000 카드(139동 84A 중/26층) 설명: '전세안고가능한 매매도있음, 근저당가능한 매매도있음' — 근저당 가능 매매의 가격·한도는 적혀 있지 않음"),
}
X84 = {("bp_sbp2", "extra_92"): mg(442000, "104동 고/12층 카드 설명: '근저당가능한 매매44.2억도있음, 세안고가능한 매매도있음' — 근저당 가능 매매 44.2억, 한도는 적혀 있지 않음")}
DATE = "2026-12-13"
dry = "--dry-run" in sys.argv
def patch_reads(reads, size):
    n = 0
    M = M84 if size == 84 else M59
    for x in reads:
        if x["complex_id"] in M and "seller_mortgage" not in x:
            x["seller_mortgage"] = M[x["complex_id"]]; n += 1
        if size == 84:
            for k, e in (x.get("extras") or {}).items():
                if (x["complex_id"], k) in X84 and "seller_mortgage" not in e:
                    e["seller_mortgage"] = X84[(x["complex_id"], k)]; n += 1
    return n
def patch_json(path, wrap, size_of):
    d = json.load(open(path, encoding="utf-8")); n = 0
    reads = d["reads"] if wrap else d
    if wrap:
        n = patch_reads(reads, size_of)
    else:
        for x in reads:  # out_*.json: 읽기마다 size가 있음
            n += patch_reads([x], x["size"])
    if n and not dry:
        json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("json", os.path.relpath(path, HERE), "+%d" % n)
def patch_csv(path, cols, M, extra=False):
    I.ensure_cols(path, cols)
    rows = I.read_csv(path); n = 0
    for r in rows:
        if r["date"] != DATE: continue
        v = X84.get((r["complex_id"], r.get("extra_key"))) if extra else M.get(r["complex_id"])
        if v and not r.get("seller_mortgage"):
            r["seller_mortgage"] = json.dumps(v, ensure_ascii=False, separators=(",", ":")); n += 1
    if not dry: I.write_all(path, cols, rows)
    print("csv", os.path.relpath(path, HERE), "+%d" % n)
D = os.path.join(HERE, "data")
patch_json(os.path.join(D, "naver_daily", DATE + ".json"), True, 84)
patch_json(os.path.join(D, "naver_daily59", DATE + ".json"), True, 59)
for i in range(1, 11):
    p = os.path.join(D, "work_1213", "out_%d.json" % i)
    if os.path.exists(p): patch_json(p, False, None)
patch_csv(I.CSV_MAIN, I.COLS, M84)
patch_csv(I.CSV_EXTRA, I.XCOLS, None, extra=True)
patch_csv(I.CSV59_CANON, I.COLS, M59)
