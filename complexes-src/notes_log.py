#!/usr/bin/env python3
"""대표단지 특이사항 기록(append-only). data/notes_log.csv.

자동(ingest_naver.py): 실거주 제외, 이상 저가, 전일 대비 5% 이상 변동, 기록 최저.
수동: python3 add_note.py --complex md_7 --size 59 --type url_fix --detail "..."
      python3 notes_log.py --backfill 2026-12-05
--replace 로 같은 날짜를 다시 넣으면 그 날짜·평형(84/59)의 자동 행만 지우고 다시 씁니다. 수동 행은 그대로 둡니다.
"""
from __future__ import annotations
import csv, json, os, re, sys
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PATH = os.path.join(HERE, "data", "notes_log.csv")
COLS = ["date", "time_kst", "complex_id", "complex_name", "size", "type", "detail", "source", "event_key"]
TYPES = ("excluded", "abnormal_low", "chg_5pct", "new_low", "url_fix", "read_fail", "data_note")
SIZES = ("84", "59", "all")
KST = timezone(timedelta(hours=9))
CHG_PCT = 5.0  # 전일 대비 절댓값 이 % 이상이면 기록

def log_path(path=None):
    return path or DEFAULT_PATH

def now_kst(dt=None):
    dt = dt or datetime.now(KST)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)
    return dt.astimezone(KST).strftime("%Y-%m-%d %H:%M KST")

def eok(m):
    try:
        m = int(m)
    except (TypeError, ValueError):
        return ""
    return ("%g억" % (m / 10000.0))

def to_int(v):
    if v in (None, "", "null"):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None

def parse_list(v):
    if v is None or v == "":
        return []
    if isinstance(v, list):
        return v
    if isinstance(v, str):
        try:
            x = json.loads(v)
            return x if isinstance(x, list) else []
        except Exception:
            return []
    return []

def parse_abn(v):
    if v in (None, "", False, "false", "False"):
        return None
    if isinstance(v, dict):
        return v if v.get("flag") else None
    if isinstance(v, str):
        try:
            x = json.loads(v)
        except Exception:
            return None
        return x if isinstance(x, dict) and x.get("flag") else None
    return None

def excl_kind(reason):
    s = reason or ""
    if re.search(r"갭투|투자용", s):
        return "갭투자"
    if re.search(r"세안|전세|월세|임대차|세입자|세끼|끼고", s):
        return "세안고"
    if re.search(r"현금청산|입주권", s):
        return "현금청산·입주권 없음"
    if re.search(r"입주", s):
        return "입주 불가"
    if re.search(r"지분", s):
        return "지분"
    if re.search(r"경매", s):
        return "경매"
    if re.search(r"토지거래", s):
        return "토지거래허가"
    if re.search(r"대지권", s):
        return "대지권 미등기"
    if re.search(r"일부 매도", s):
        return "일부 매도"
    return (s[:12] if len(s) > 12 else s) or "조건"

def read_log(path=None):
    path = log_path(path)
    if not os.path.exists(path):
        return []
    return list(csv.DictReader(open(path, encoding="utf-8-sig")))

def write_log(rows, path=None):
    path = log_path(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c) or "" for c in COLS})
    os.replace(tmp, path)

def sort_key(r):
    return (r.get("date") or "", r.get("time_kst") or "", r.get("size") or "", r.get("complex_id") or "", r.get("type") or "", r.get("event_key") or "")

def upsert(new_rows, path=None, drop=None):
    """drop(row)->True 인 기존 행을 빼고 new_rows를 event_key 기준으로 합친 뒤 저장. 반환은 추가된 행 수."""
    old = read_log(path)
    if drop:
        old = [r for r in old if not drop(r)]
    have = {r.get("event_key") for r in old if r.get("event_key")}
    added = []
    for r in new_rows:
        k = r.get("event_key") or ""
        if k and k in have:
            continue
        old.append({c: r.get(c) or "" for c in COLS})
        if k:
            have.add(k)
        added.append(r)
    old.sort(key=sort_key)
    write_log(old, path)
    return len(added)

def names_map(root=None):
    root = root or HERE
    out = {}
    for fn in ("naver_targets.json", "complexes_config.json"):
        p = os.path.join(root, fn)
        if not os.path.exists(p):
            continue
        raw = json.load(open(p, encoding="utf-8"))
        items = raw.get("targets") or raw.get("complexes") or []
        for t in items:
            cid = t.get("complex_id") or t.get("id")
            nm = t.get("name")
            if cid and nm:
                out[cid] = nm
    return out

def _hist(history_rows, today):
    """단지별: 직전 날짜 최저가, 오늘 이전 최저가."""
    last, prev_date, lows = {}, {}, {}
    for r in history_rows:
        d, cid = r.get("date") or "", r.get("complex_id") or ""
        p = to_int(r.get("lowest_ask_manwon"))
        if not cid or not d or d >= today or p is None:
            continue
        if cid not in prev_date or d > prev_date[cid]:
            prev_date[cid], last[cid] = d, p
        lows[cid] = p if cid not in lows else min(lows[cid], p)
    return last, lows

def events_from_reads(date, size, reads, history_rows, names, now=None):
    last, lows = _hist(history_rows, date)
    ev = []
    for r in reads:
        cid = r.get("complex_id") or ""
        name = names.get(cid) or r.get("complex_name") or cid
        t = r.get("read_at") or now or now_kst()
        p = to_int(r.get("lowest_ask_manwon"))
        p2 = to_int(r.get("second_price_manwon") or r.get("next_price_manwon"))
        for i, x in enumerate(parse_list(r.get("excluded_listings"))):
            if not isinstance(x, dict):
                continue
            px, reason = to_int(x.get("price_manwon")), (x.get("reason") or "").strip()
            kind = excl_kind(reason)
            bits = [kind]
            if px is not None:
                bits.append(eok(px))
            loc = " ".join(s for s in ((x.get("dong") or "") and (str(x.get("dong")) if str(x.get("dong")).endswith("동") else str(x.get("dong")) + "동"), x.get("floor") or "", x.get("type") or "") if s)
            if loc:
                bits.append(loc)
            if reason:
                bits.append("· " + reason)
            ev.append(_row(date, t, cid, name, size, "excluded",
                           " ".join(bits), "auto",
                           "%s|%s|%s|excluded|%s|%s|%s" % (date, cid, size, i, px if px is not None else "", reason)))
        abn = parse_abn(r.get("abnormal_low"))
        if abn and p is not None and p2 is not None:
            gap = (p2 - p) * 100.0 / p2 if p2 else 0
            note = (abn.get("note") or "").strip()
            detail = "이상 저가 %s → 다음 %s (약 %.1f%% 낮음)" % (eok(p), eok(p2), gap)
            if note:
                detail += " · " + note
            ev.append(_row(date, t, cid, name, size, "abnormal_low", detail, "auto",
                           "%s|%s|%s|abnormal_low|%s|%s" % (date, cid, size, p, p2)))
        prev = last.get(cid)
        if p is not None and prev not in (None, 0):
            pct = (p - prev) * 100.0 / prev
            if abs(pct) >= CHG_PCT:
                detail = "전일 대비 %s → %s (%s%.1f%%)" % (eok(prev), eok(p), "+" if pct > 0 else "", pct)
                ev.append(_row(date, t, cid, name, size, "chg_5pct", detail, "auto",
                               "%s|%s|%s|chg_5pct|%s|%s" % (date, cid, size, prev, p)))
        low = lows.get(cid)
        if p is not None and low is not None and p < low:
            ev.append(_row(date, t, cid, name, size, "new_low",
                           "기록 최저 %s (이전 최저 %s)" % (eok(p), eok(low)), "auto",
                           "%s|%s|%s|new_low|%s|%s" % (date, cid, size, low, p)))
    return ev

def _row(date, time_kst, cid, name, size, typ, detail, source, key):
    return {"date": date, "time_kst": time_kst, "complex_id": cid, "complex_name": name,
            "size": size, "type": typ, "detail": detail, "source": source, "event_key": key}

def append_from_ingest(date, size, reads, history_rows, names, replace=False, path=None, now=None):
    ev = events_from_reads(date, size, reads, history_rows, names, now=now)
    def drop(r):
        return bool(replace and r.get("source") == "auto" and r.get("date") == date and r.get("size") == size)
    n = upsert(ev, path=path, drop=drop)
    return n, len(ev)

def append_manual(date, time_kst, complex_id, complex_name, size, typ, detail, path=None):
    if typ not in TYPES:
        raise ValueError("type은 %s 중 하나여야 해요" % ", ".join(TYPES))
    if size not in SIZES:
        raise ValueError("size는 84, 59, all 중 하나여야 해요")
    if not (detail or "").strip():
        raise ValueError("detail이 비어 있어요")
    date = date or now_kst()[:10]
    time_kst = time_kst or now_kst()
    key = "manual|%s|%s|%s|%s|%s" % (date, complex_id or "", size, typ, re.sub(r"\s+", " ", detail.strip())[:180])
    row = _row(date, time_kst, complex_id or "", complex_name or "", size, typ, detail.strip(), "manual", key)
    n = upsert([row], path=path)
    return n, row

def load_reads_json(path):
    d = json.load(open(path, encoding="utf-8"))
    return d.get("date"), d.get("reads") or []

def backfill(date, root=None, path=None, extra_manual=None):
    """그날의 84·59 원본 JSON과 호가 CSV로 자동 행을 다시 쓰고, 지정한 수동 행을 덧붙입니다."""
    root = root or HERE
    path = log_path(path)
    names = names_map(root)
    added = 0
    for size, jrel, csvrel in (
        ("84", os.path.join("data", "naver_daily", date + ".json"), os.path.join("data", "naver_asks_daily.csv")),
        ("59", os.path.join("data", "naver_daily59", date + ".json"), os.path.join("data", "naver_asks_daily59.csv")),
    ):
        jp, cp = os.path.join(root, jrel), os.path.join(root, csvrel)
        if not os.path.exists(jp):
            # 59 첫날 호환 경로
            if size == "59":
                jp = os.path.join(root, "data", "naver_weekly59", date + ".json")
                if not os.path.exists(cp):
                    cp = os.path.join(root, "data", "naver_weekly59.csv")
            if not os.path.exists(jp):
                continue
        _, reads = load_reads_json(jp)
        hist = list(csv.DictReader(open(cp, encoding="utf-8-sig"))) if os.path.exists(cp) else []
        n, _ = append_from_ingest(date, size, reads, hist, names, replace=True, path=path)
        added += n
    if extra_manual:
        for m in extra_manual:
            n, _ = append_manual(m.get("date") or date, m.get("time_kst"), m.get("complex_id") or "",
                                 m.get("complex_name") or names.get(m.get("complex_id") or "", ""),
                                 m.get("size") or "all", m["type"], m["detail"], path=path)
            added += n
    return added

BACKFILL_MANUAL_2026_12_05 = [
    {"date": "2026-12-05", "time_kst": "2026-12-05 17:07 KST", "complex_id": "md_7", "complex_name": "목동신시가지 7단지",
     "size": "59", "type": "url_fix",
     "detail": "filtered_url_59 정렬 토큰을 PRmplCE_ASC → PRICE_ASC로 고침(다른 값은 그대로, 호가 재확인 없음)."},
    {"date": "2026-12-05", "time_kst": "2026-12-05 17:07 KST", "complex_id": "dj_parkxi", "complex_name": "상도파크자이",
     "size": "59", "type": "url_fix",
     "detail": "filtered_url_59 layer JSON에 articleSortingType=PRICE_ASC를 넣음(형식은 다른 59 URL과 같았음, 호가 재확인 없음)."},
    {"date": "2026-12-05", "time_kst": "2026-12-05 17:07 KST", "complex_id": "", "complex_name": "",
     "size": "59", "type": "data_note",
     "detail": "59㎡ 호가 갱신을 주 1회(금요일)에서 매일로 바꿈. 실거래(국토부)는 매주 유지. 2026-12-05 기록이 첫 일일 값."},
    {"date": "2026-12-05", "time_kst": "2026-12-05 16:14 KST", "complex_id": "ys_hangaram", "complex_name": "이촌 한가람",
     "size": "84", "type": "data_note",
     "detail": "대표단지 #30으로 추가(용산구 이촌동, naver_id 867). 84 호가 required_from 2026-12-06(12-05 기록은 있음)."},
    {"date": "2026-12-05", "time_kst": "2026-12-05 16:14 KST", "complex_id": "ys_gangchon", "complex_name": "이촌 강촌",
     "size": "84", "type": "data_note",
     "detail": "대표단지 #31으로 추가(용산구 이촌동, naver_id 761). 네이버 84 타입은 84.9C/84.77A/84.85B. required_from 2026-12-06(12-05 기록은 있음)."},
]

def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backfill", metavar="YYYY-MM-DD", help="그날 84·59 원본에서 자동 특이사항을 다시 쓰고, 12-05면 수동 메모도 덧붙임")
    ap.add_argument("--file", default=None)
    a = ap.parse_args(argv)
    if a.backfill:
        extra = BACKFILL_MANUAL_2026_12_05 if a.backfill == "2026-12-05" else None
        n = backfill(a.backfill, path=a.file, extra_manual=extra)
        print("특이사항 기록: %s · %d행 추가(또는 이미 있음) → %s" % (a.backfill, n, log_path(a.file)))
        return 0
    ap.print_help(); return 2

if __name__ == "__main__":
    sys.exit(main())
