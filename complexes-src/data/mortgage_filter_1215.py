#!/usr/bin/env python3
"""2026-12-15 기준(집주인 대출 형태만) 재정리: 12/13·12/14 daily JSON(84·59·extras)과 CSV 3종의 seller_mortgage.
기준을 통과하지 못하면 비우고, 원문 note에 다른 통과 카드가 가격까지 명확히 적혀 있으면 그 카드로 바꾼다. 다른 값은 건드리지 않는다.
사용: python3 data/mortgage_filter_1215.py [--dry-run]"""
import json, os, sys, csv, io
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import ingest_naver as I
dry = "--dry-run" in sys.argv
NONE = "금액 미기재(협의)"
DROP = object()
# (date, size, complex_id, extra_key or None) -> DROP 또는 새 값
PLAN = {}
for d in ("2026-12-13",):
    for k in [(84, "bp_onebailey", None), (84, "bp_sbp2", None), (84, "bp_sbp2", "extra_92"), (84, "bp_banpoxi", None), (59, "bp_onebailey", None), (59, "bp_banpoxi", None)]:
        PLAN[(d,) + k] = DROP
for k in [(84, "bp_banpoxi", None), (59, "bp_onebailey", None), (59, "bp_banpoxi", None), (59, "gc_sur", None)]:
    PLAN[("2026-12-14",) + k] = DROP
PLAN[("2026-12-14", 84, "dc_eunma", None)] = {"price_manwon": 309000, "loan_limit": "10억",
    "note": "10동 저/14층 30.9억 \"집주인 근저당 10억 가능\" (이전 기록 카드 28동 30.88억은 \"전세안고가능한 매매도있음,근저당10억가능\"이라 제외하고 같은 note의 통과 카드로 바꿈)"}
PLAN[("2026-12-14", 84, "bp_sbp2", "extra_92")] = {"price_manwon": 442000, "loan_limit": NONE,
    "note": "109동 중/12층 44.2억 카드 \"근저당가능 초급매 한강뷰\" (같은 note의 104동 44억 카드 \"근저당가능한 매매44.2억도있음,세안고가능한 매매도있음\"은 세안고 문구가 있어 제외)"}
changes = []
def fmt(m): return "없음" if not m else "%s · %s" % ("가격 미기재" if m.get("price_manwon") is None else "%s만원" % m["price_manwon"], m.get("loan_limit"))
def apply(o, key, where):
    if key not in PLAN: return False
    old = o.get("seller_mortgage")
    if not old: return False
    new = PLAN[key]
    if new is DROP:
        del o["seller_mortgage"]; changes.append((key, where, fmt(old), "비움", old.get("note")))
    else:
        o["seller_mortgage"] = dict(new); changes.append((key, where, fmt(old), fmt(new), old.get("note")))
    return True
def walk(reads, date, size, where):
    n = 0
    for x in reads:
        n += apply(x, (date, size, x["complex_id"], None), where)
        if size == 84:
            for k, e in (x.get("extras") or {}).items():
                n += apply(e, (date, 84, x["complex_id"], k), where + " extra:" + k)
    return n
D = os.path.join(HERE, "data")
for date in ("2026-12-13", "2026-12-14"):
    for sub, size in (("naver_daily", 84), ("naver_daily59", 59)):
        p = os.path.join(D, sub, date + ".json")
        d = json.load(open(p, encoding="utf-8"))
        n = walk(d["reads"], date, size, os.path.relpath(p, HERE))
        if n and not dry: open(p, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=1))
for fn, size, extra in (("naver_asks_daily.csv", 84, False), ("naver_asks_daily59.csv", 59, False), ("naver_asks_daily_extra.csv", 84, True)):
    p = os.path.join(D, fn)
    raw = open(p, "rb").read(); bom = raw.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
    cols = list(rows[0].keys()); n = 0
    for r in rows:
        key = (r["date"], size, r["complex_id"], r.get("extra_key") if extra else None)
        if key in PLAN and r.get("seller_mortgage"):
            old = json.loads(r["seller_mortgage"]); new = PLAN[key]
            r["seller_mortgage"] = "" if new is DROP else json.dumps(new, ensure_ascii=False, separators=(",", ":"))
            changes.append((key, fn, fmt(old), "비움" if new is DROP else fmt(new), old.get("note"))); n += 1
    if n and not dry:
        buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n"); w.writeheader(); w.writerows(rows)
        open(p, "wb").write((b"\xef\xbb\xbf" if bom else b"") + buf.getvalue().encode("utf-8"))
for c in changes:
    print(" | ".join([c[0][0], str(c[0][1]), c[0][2] + ("/" + c[0][3] if c[0][3] else ""), c[1], "이전: " + c[2], "이후: " + c[3]]))
print("변경", len(changes), "(dry)" if dry else "")
