#!/usr/bin/env python3
"""브라우저 도우미가 찾은 네이버 id·필터 URL을 naver_targets.json에 합칩니다(없는 단지는 건드리지 않음).

입력(JSON 배열) 항목 예:
  {"complex_id":"ys_hangaram","naver_id":"123","naver_name":"이촌한가람","filtered_url":"https://fin.land.naver.com/map?layer=...",
   "types":["114.5㎡ (전용84.89)"],
   "filtered_url_59":"https://fin.land.naver.com/map?layer=...","types_59":["80㎡ (전용59.88)"]}
 - 84 항목(naver_id·filtered_url·types)과 59 항목(filtered_url_59·types_59)은 각각 선택. 한 번에 둘 다 가능.
 - 주소는 fin.land.naver.com/map?layer= 토큰이 있고 tradeTypes=A1 이어야 함(손으로 만든 주소 거부).
 - 84 URL이 채워지면 naver_pending 해제, 59 URL이 채워지면 naver_pending_59 해제(각 url_verified* = true).
사용: python3 apply_naver_targets.py data/naver_new_targets_2026-12-05b.json [--dry-run]
"""
import argparse, json, os, re, sys, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__)); TARGETS = os.path.join(HERE, "naver_targets.json")
PFX = "https://fin.land.naver.com/map?"

def layer_info(u):
    tok = (urllib.parse.parse_qs(urllib.parse.urlparse(u or "").query).get("layer") or [""])[0]
    info = {"token": tok, "sort": None, "trade": None, "cid": None, "ok": False}
    if not tok:
        return info
    try:
        from lzstring import LZString
        raw = LZString().decompressFromEncodedURIComponent(tok)
        j = json.loads(raw) if raw else None
        sp = (j[0].get("searchParams") or {}) if isinstance(j, list) and j else {}
        info["sort"] = sp.get("articleSortingType")
        info["trade"] = sp.get("articleTradeTypes")
        info["cid"] = (j[0].get("params") or {}).get("complexId") if isinstance(j, list) and j else None
        info["ok"] = True
    except Exception:
        pass
    return info

def check_url(tag, u, errs, warns=None, cid=None):
    """fin.land /map 주소 + layer= 토큰 + 매매(A1). 쿼리 순서는 layer=가 앞에 오지 않아도 됨."""
    if (not isinstance(u, str) or not u.startswith(PFX) or "layer=" not in u
            or "tradeTypes=A1" not in u):
        errs.append("%s: fin.land.naver.com/map?…layer=… (tradeTypes=A1) 전체 주소가 아님" % tag); return
    info = layer_info(u)
    if len(info["token"]) < 40:
        errs.append("%s: layer= 토큰이 너무 짧음" % tag); return
    if info["ok"] and info["trade"] and "A1" not in str(info["trade"]):
        errs.append("%s: layer 토큰의 거래유형이 매매(A1)가 아님 (%s)" % (tag, info["trade"])); return
    if info["ok"] and cid and info["cid"] not in (None, "", int(cid) if str(cid).isdigit() else None, cid, int(cid) if str(cid).isdigit() else cid):
        # complexId may be int
        try:
            if int(info["cid"]) != int(cid):
                errs.append("%s: layer complexId %s ≠ naver_id %s" % (tag, info["cid"], cid)); return
        except (TypeError, ValueError):
            if str(info["cid"]) != str(cid):
                errs.append("%s: layer complexId %s ≠ naver_id %s" % (tag, info["cid"], cid)); return
    # 정렬 없음·깨진 토큰: 매물이 적어 정렬을 못 맞춘 경우(md_7, dj_parkxi)는 메모만 남기고 수용
    if info["ok"] and info["sort"] not in (None, "PRICE_ASC"):
        if warns is not None: warns.append("%s: 정렬 토큰이 PRICE_ASC가 아님(%s) — 수용하고 메모" % (tag, info["sort"]))
        return "bad_sort:%s" % info["sort"]
    if info["ok"] and info["sort"] is None:
        if warns is not None: warns.append("%s: layer에 정렬(PRICE_ASC) 없음 — 수용하고 메모" % tag)
        return "no_sort"
    return info.get("sort")

def apply(items, T):
    by = {t["complex_id"]: t for t in T["targets"]}
    errs, log, warns = [], [], []
    flags = {}
    for it in items:
        cid = it.get("complex_id"); t = by.get(cid)
        if not t:
            errs.append("%s: 대상 목록에 없는 단지" % cid); continue
        nid = it.get("naver_id") or t.get("naver_id")
        if it.get("filtered_url"):
            flags[(cid, "84")] = check_url(cid + " 84", it["filtered_url"], errs, warns, nid)
            if not re.fullmatch(r"\d+", str(nid or "")):
                errs.append("%s: naver_id(숫자) 필요" % cid)
            if not it.get("types"):
                errs.append("%s: types(체크한 84 타입 이름) 필요" % cid)
        if it.get("filtered_url_59"):
            flags[(cid, "59")] = check_url(cid + " 59", it["filtered_url_59"], errs, warns, nid)
            if not t.get("has59"):
                errs.append("%s: 59 대상이 아닌 단지(has59=false)" % cid)
            if not it.get("types_59"):
                errs.append("%s: types_59(체크한 59 타입 이름) 필요" % cid)
        if not it.get("filtered_url") and not it.get("filtered_url_59"):
            errs.append("%s: filtered_url 또는 filtered_url_59 필요" % cid)
    if errs:
        return errs, log, warns
    for it in items:
        t = by[it["complex_id"]]
        if it.get("filtered_url"):
            # 이미 확인된 84 URL은 덮어쓰지 않음(신규·pending만 채움)
            if t.get("filtered_url") and not t.get("naver_pending"):
                log.append("%s 84 URL 유지(기존)" % t["complex_id"])
            else:
                t["naver_id"] = str(it.get("naver_id") or t.get("naver_id")); t["naver_name"] = it.get("naver_name") or t.get("naver_name") or ""
                t["filtered_url"] = it["filtered_url"]; t["types"] = it["types"]
                t.pop("naver_pending", None); t["url_verified"] = True
                note = "2026-12-05 브라우저 도우미가 채움. 84 URL은 layer= 토큰 해독으로 확인(목록을 다시 열지는 않음)."
                t["setup_note"] = ((t.get("setup_note") or "") + " " + note).strip()
                log.append("%s 84 URL 반영" % t["complex_id"])
        if it.get("filtered_url_59"):
            if not t.get("naver_id") and it.get("naver_id"):
                t["naver_id"] = str(it["naver_id"])
            t["filtered_url_59"] = it["filtered_url_59"]; t["types_59"] = it["types_59"]
            t["naver_pending_59"] = False; t["url_verified_59"] = True
            fl = flags.get((it["complex_id"], "59"))
            extra = ""
            if fl == "no_sort":
                extra = " 2026-12-05: 매물이 적어 목록 정렬(PRICE_ASC)을 맞추지 못한 URL을 그대로 씀."
            elif isinstance(fl, str) and fl.startswith("bad_sort:"):
                extra = " 2026-12-05: 정렬 토큰이 깨져 있음(%s). 매물이 적어 정렬을 못 맞춘 채로 이 URL을 씀." % fl.split(":",1)[1]
            if extra:
                t["setup_note_59"] = ((t.get("setup_note_59") or "") + extra).strip()
                t["url_verified_59"] = False  # 정렬 이슈가 있어 완전 확인은 아님
            log.append("%s 59 URL 반영" % t["complex_id"] + ((" (%s)" % fl) if isinstance(fl, str) and "sort" in str(fl) else ""))
        if it.get("note"):
            t["setup_note"] = (t.get("setup_note") or "") + " " + it["note"]
    return errs, log, warns

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file"); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    T = json.load(open(TARGETS, encoding="utf-8")); items = json.load(open(a.file, encoding="utf-8"))
    if isinstance(items, dict):
        items = items.get("targets") or []
    errs, log, warns = apply(items, T)
    if errs:
        print("거부: %d건 — naver_targets.json은 그대로예요." % len(errs))
        for e in errs: print("  -", e)
        return 2
    for w in warns:
        print("주의:", w)
    print("; ".join(log))
    if a.dry_run:
        return 0
    json.dump(T, open(TARGETS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("naver_targets.json 갱신")
    return 0

if __name__ == "__main__":
    sys.exit(main())
