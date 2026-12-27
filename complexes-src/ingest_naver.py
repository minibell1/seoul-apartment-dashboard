#!/usr/bin/env python3
"""네이버부동산(fin.land) 일일 호가 확인 결과를 검증해 CSV에 덧붙이고 complexes.html을 다시 만든다.

  python3 ingest_naver.py data/naver_daily/YYYY-MM-DD.json            # 검증 → 추가 → 빌드
  python3 ingest_naver.py data/naver_daily/YYYY-MM-DD.json --dry-run  # 검증만
  python3 ingest_naver.py --daily59 data/naver_daily59/YYYY-MM-DD.json   # 59㎡대 일일 호가(84와 별도 CSV). --weekly59는 같은 동작의 옛 이름
  옵션: --no-build, --replace(같은 날짜 재확인), --accept-outlier <complex_id>(사람이 화면을 다시 확인한 뒤에만, 여러 번 가능)

검증(하나라도 실패하면 아무것도 쓰지 않음, 종료 코드 2):
  - naver_targets.json의 27개 단지가 빠짐없이·중복 없이 있음
  - 날짜 형식, 미래 날짜 아님, CSV에 같은 날짜·단지 행이 이미 없음(추가 전용)
  - read_at = 'YYYY-MM-DD HH:MM KST', 날짜가 파일 날짜와 같고 지금+10분보다 늦지 않음
  - 가격은 만원 정수, 3억~300억(30000~3000000). 억 단위로 적은 듯하면 안내
  - 10배 오류 방지: 직전 기록 대비 1/3배 미만·3배 초과면 거부, 최근 실거래 대비도 같은 기준
  - second_price ≥ lowest, count_at_lowest 1 이상·header_count 이하, 매물 0건이면 가격 null
  - 2026-12-05부터: excluded_listings(목록, 없으면 []), abnormal_low(false 또는 객체) 필수.
    실거주 가능 최저가만 가격 칸에 넣고, 세안고·현금청산(매물)/입주권 없음 등은 excluded_listings에 적음.
    매물 0건인 날은 header_count 0 · 가격·동·타입·층 null · excluded_listings [] · abnormal_low false 로 적음(없는 날을 이전 값으로 채우지 않음).
  - 같은 날짜를 다시 넣을 때는 --replace (기존 그 날짜 행을 지우고 이 파일로 교체)
  - (선택, 2026-12-14~) seller_mortgage: 근저당 설정 가능 매물을 실거주 최저 호가와 별도로 기록. 없으면 칸을 생략하거나 null.
    {"price_manwon": 그 매물의 매매 호가(만원 정수, 적혀 있을 때만, 아니면 null), "loan_limit": "6억" 또는 "최대 10억" (금액이 없으면 "금액 미기재(협의)"), "note": 매물 설명 원문 근거}
    일일 CSV·참고 CSV의 seller_mortgage 칸(JSON 문자열, 빈 칸 = 없음)에 들어갑니다. 예전 CSV에 이 칸이 없어도 그대로 읽고, 다음 추가 때 빈 칸으로 채워 넣습니다.
"""
import argparse, csv, io, json, os, re, sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
TARGETS = os.path.join(HERE, "naver_targets.json")
DATA = os.path.join(HERE, "data")
CSV_MAIN = os.path.join(DATA, "naver_asks_daily.csv")
CSV_EXTRA = os.path.join(DATA, "naver_asks_daily_extra.csv")
CSV59_CANON = os.path.join(DATA, "naver_asks_daily59.csv")
CSV59_LEGACY = os.path.join(DATA, "naver_weekly59.csv")
CSV59 = CSV59_CANON
ARCH59_DIR = os.path.join(DATA, "naver_daily59")
ARCH59_LEGACY_DIR = os.path.join(DATA, "naver_weekly59")

def resolve_csv59():
    """기본 경로(naver_asks_daily59.csv)를 쓰고, 아직 없으면 예전 naver_weekly59.csv를 읽는다.
    테스트가 CSV59를 다른 곳으로 바꿔 둔 경우에는 그 경로만 쓴다."""
    if os.path.exists(CSV59):
        return CSV59

def write_notes(date, size, reads, history_rows, targets, replace=False):
    """성공한 읽기만 특이사항 로그에 남긴다. 경로는 DATA/notes_log.csv(테스트는 DATA를 바꾸면 따라감)."""
    import notes_log as NL
    names = {t["complex_id"]: t.get("name") or t["complex_id"] for t in targets.get("targets") or []}
    path = os.path.join(DATA, "notes_log.csv")
    n, tot = NL.append_from_ingest(date, size, reads, history_rows, names, replace=replace, path=path)
    print("특이사항: %s %s㎡ %d건 기록%s" % (date, size, n, "" if n == tot else " (중복 %d건 생략)" % (tot - n)))
    return path
    if CSV59 == CSV59_CANON and os.path.exists(CSV59_LEGACY):
        return CSV59_LEGACY
    return CSV59

def write_notes(date, size, reads, history_rows, targets, replace=False):
    """성공한 읽기만 특이사항 로그에 남긴다. 경로는 DATA/notes_log.csv(테스트는 DATA를 바꾸면 따라감)."""
    import notes_log as NL
    names = {t["complex_id"]: t.get("name") or t["complex_id"] for t in targets.get("targets") or []}
    path = os.path.join(DATA, "notes_log.csv")
    n, tot = NL.append_from_ingest(date, size, reads, history_rows, names, replace=replace, path=path)
    print("특이사항: %s %s㎡ %d건 기록%s" % (date, size, n, "" if n == tot else " (중복 %d건 생략)" % (tot - n)))
    return path

DEALS_JSON = os.path.join(DATA, "complexes_data.json")
SOURCE = "네이버부동산(fin.land)"
COLS = ["date", "complex_id", "header_count", "lowest_ask_manwon", "lowest_dong", "lowest_type", "lowest_floor",
        "count_at_lowest", "second_price_manwon", "second_dong", "second_type", "second_floor",
        "excluded_listings", "abnormal_low", "source", "read_at", "notes", "seller_mortgage"]
XCOLS = ["date", "complex_id", "extra_key", "header_count", "lowest_ask_manwon", "lowest_dong", "lowest_type", "lowest_floor",
         "count_at_lowest", "second_price_manwon", "second_dong", "second_type", "second_floor",
         "excluded_listings", "abnormal_low", "source", "read_at", "notes", "seller_mortgage"]
PMIN, PMAX = 30000, 3000000      # 3억 ~ 300억(만원)
RATIO = 3.0                       # 직전 값·최근 실거래 대비 이 배수 밖이면 단위 오류 의심
ABN_RATIO = 5                     # 이상 저가: 실거주 최저가가 다음 가격보다 이 % 이상 낮음(경계 포함)

def is_abnormal_gap(p, p2):
    """최저가 p가 다음 가격 p2보다 ABN_RATIO% 이상 낮으면 True. 정확히 5%는 포함, 그 미만은 제외(정수 계산)."""
    if not isinstance(p, int) or isinstance(p, bool) or not isinstance(p2, int) or isinstance(p2, bool):
        return False
    if p2 <= 0 or p < 0 or p >= p2:
        return False
    return (p2 - p) * 100 >= p2 * ABN_RATIO

RULE_FROM = "2026-12-05"          # 실거주 제외·이상 저가 규칙을 적용한 첫날
NEXT_ALIAS = (("next_price_manwon", "second_price_manwon"), ("next_dong", "second_dong"),
              ("next_type", "second_type"), ("next_floor", "second_floor"))
EXCL_KEYS = ("price_manwon", "dong", "type", "floor", "reason")
KST = timezone(timedelta(hours=9))
MG_NONE = "금액 미기재(협의)"      # 근저당 가능 금액이 매물 설명에 없을 때 loan_limit에 적는 말
MG_KEYS = ("price_manwon", "loan_limit", "note")

def now_kst():
    return datetime.now(KST).replace(tzinfo=None)

def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def last_values(rows, key_fn):
    last = {}
    for r in sorted(rows, key=lambda r: (r["date"], r.get("read_at", ""))):
        if r.get("lowest_ask_manwon"):
            last[key_fn(r)] = (r["date"], int(r["lowest_ask_manwon"]))
    return last

def latest_deals(series84=True):
    """단지별 최근 유효 실거래(날짜, 만원). series84=False면 59㎡대(s59) 거래."""
    if not os.path.exists(DEALS_JSON):
        return {}
    out = {}
    for c in json.load(open(DEALS_JSON, encoding="utf-8"))["complexes"]:
        src = c if series84 else (c.get("s59") or {})
        v = [d for d in src.get("deals", []) if not d[4]]
        if v:
            out[c["id"]] = (v[-1][0], v[-1][1])
    return out

def targets59(targets):
    """naver_targets.json → 59㎡ 일일 호가 대상(has59=true인 단지만). 필드를 84 검증 로직과 같은 모양으로 바꿈."""
    out = []
    for t in targets["targets"]:
        if not t.get("has59") or t.get("ask_off_59"):   # ask_off_59: 매물이 계속 0건이라 읽기에서 뺀 59 슬롯(2026-12-27)
            continue
        out.append({"complex_id": t["complex_id"], "name": t.get("name"),
                    "naver_id": t.get("naver_id") if t.get("filtered_url_59") else "",
                    "filtered_url": t.get("filtered_url_59") or "",
                    "naver_pending": bool(t.get("naver_pending_59") and not t.get("filtered_url_59")),
                    "required_from": t.get("required_from_59"), "extra_reads": []})
    return {"targets": out}

def eok(m):
    return "%s억" % (("%.2f" % (m / 10000)).rstrip("0").rstrip("."))

def apply_aliases(tag, r, errs):
    for a, b in NEXT_ALIAS:
        if a in r and r[a] is not None:
            if r.get(b) is not None and r[a] != r[b]:
                errs.append("%s: %s와 %s 값이 다름(%r vs %r)" % (tag, a, b, r[a], r[b]))
            else:
                r[b] = r[a]

def check_price(tag, label, p, errs):
    if not isinstance(p, int) or isinstance(p, bool):
        errs.append("%s: %s이 만원 정수가 아님(%r)" % (tag, label, p)); return False
    if not (PMIN <= p <= PMAX):
        hint = " — 억 단위로 적은 듯(만원으로: 45억=450000)" if 3 <= p <= 300 else (" — 원 단위로 적은 듯" if p > PMAX * 1000 else "")
        errs.append("%s: %s %d만원이 범위(3억~300억) 밖%s" % (tag, label, p, hint)); return False
    return True

def check_excluded(tag, r, hc, errs, warns=None):
    ex = r.get("excluded_listings", None)
    if ex is None:
        return None
    if not isinstance(ex, list):
        errs.append("%s: excluded_listings는 목록이어야 함(%r)" % (tag, type(ex).__name__)); return None
    if hc is not None and len(ex) > hc:
        # 머리글 매물 수는 묶음 카드 1건. 제외 목록은 그룹 안 개별 중개 매물을 적기도 하므로 경고만.
        (warns if warns is not None else errs).append(
            "%s: 제외 %d건이 매물 수(%s)보다 많음 — 묶음 안 개별 매물을 센 경우일 수 있음" % (tag, len(ex), hc)
        )
    for i, x in enumerate(ex, 1):
        xt = "%s 제외%d" % (tag, i)
        if not isinstance(x, dict):
            errs.append("%s: 객체가 아님" % xt); continue
        if not check_price(xt, "price_manwon", x.get("price_manwon"), errs):
            continue
        if not isinstance(x.get("reason"), str) or not x["reason"].strip():
            errs.append("%s: reason(제외 사유)이 없음" % xt)
        for f in ("dong", "type", "floor"):
            if x.get(f) is not None and not isinstance(x.get(f), str):
                errs.append("%s: %s는 문자열" % (xt, f))
    return ex

def check_abnormal(tag, r, p, p2, errs, warns):
    v = r.get("abnormal_low", None)
    if v is None:
        return None
    if v is False:
        r["abnormal_low"] = False
        if p is not None and p2 is not None and is_abnormal_gap(p, p2):
            warns.append("%s: 실거주 최저가가 다음 가격보다 5%% 이상 낮은데 이상 저가 표시가 없음(%s→%s)" % (tag, eok(p), eok(p2)))
        return False
    if v is True:
        v = {"flag": True}
    if not isinstance(v, dict) or v.get("flag") not in (True, False):
        errs.append("%s: abnormal_low는 false 또는 {flag:bool, ...} 여야 함" % tag); return None
    if not v["flag"]:
        r["abnormal_low"] = False
        if p is not None and p2 is not None and is_abnormal_gap(p, p2):
            warns.append("%s: 실거주 최저가가 다음 가격보다 5%% 이상 낮은데 이상 저가 표시가 없음(%s→%s)" % (tag, eok(p), eok(p2)))
        return False
    if p is None or p2 is None:
        errs.append("%s: 이상 저가(abnormal_low)는 실거주 가능 최저가와 다음 가격이 있을 때만 표시" % tag)
        return v
    if v.get("price_manwon") is None:
        v["price_manwon"] = p
    elif v.get("price_manwon") != p:
        errs.append("%s: abnormal_low.price_manwon(%r)이 실거주 가능 최저가(%r)와 다름" % (tag, v.get("price_manwon"), p))
    for src, dst in (("lowest_dong", "dong"), ("lowest_type", "type"), ("lowest_floor", "floor")):
        if v.get(dst) is None and r.get(src):
            v[dst] = r.get(src)
    if not v.get("note"):
        v["note"] = "다음 호가보다 약 5% 이상 낮으나 사유 미기재"
    if p is not None and p2 is not None and not is_abnormal_gap(p, p2):
        errs.append("%s: 이상 저가로 표시됐으나 다음 가격과의 차이가 5%% 미만(%s→%s)" % (tag, eok(p), eok(p2)))
    r["abnormal_low"] = v
    return v

MG_REJECT = (  # 집주인 대출 형태가 아닌 문구(공백 제거 후 검사)
    ("세안고", r"세안고|세끼고|세입자승계"),
    ("전세", r"전세"),
    ("월세/임대 안고", r"(월세|임대)(안고|끼고|승계)|임대차승계|임차인"),
    ("근저당/대출 승계", r"(근저당|대출)(을|를)?(승계|안고)"),
)

def mortgage_reject_reason(note):
    """note에 세안고·전세·월세/임대 안고·임대차 승계·근저당/대출 승계 문구가 있으면 그 이름, 없으면 None."""
    t = re.sub(r"\s+", "", note or "")
    for name, pat in MG_REJECT:
        if re.search(pat, t):
            return name
    return None

def check_mortgage(tag, r, p, hc, errs, warns):
    """seller_mortgage(선택): 근저당 설정 가능 매물 정보. 없음(생략·null·false·"")이면 아무것도 하지 않는다.
    객체면 price_manwon(만원 정수 또는 null), loan_limit(문자열, 비면 '금액 미기재(협의)'), note(원문 근거, 필수)를 검사하고 정리해 r에 되돌려 둔다."""
    if "seller_mortgage" not in r:
        return None
    v = r.get("seller_mortgage")
    if v is None or v is False or v == "" or v == {}:
        r["seller_mortgage"] = None
        return None
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except Exception:
            errs.append("%s: seller_mortgage는 객체여야 함(%r)" % (tag, v[:40])); return None
    if not isinstance(v, dict):
        errs.append("%s: seller_mortgage는 객체여야 함(%r)" % (tag, type(v).__name__)); return None
    extra = [k for k in v if k not in MG_KEYS]
    if extra:
        errs.append("%s: seller_mortgage에 알 수 없는 칸 %s (허용: %s)" % (tag, ", ".join(extra), ", ".join(MG_KEYS))); return None
    if hc == 0:
        errs.append("%s: 매물 0건인데 seller_mortgage가 있음" % tag); return None
    mp = v.get("price_manwon")
    if mp is not None and not check_price(tag + " 근저당 매물", "price_manwon", mp, errs):
        return None
    if mp is not None and p is not None and mp < p:
        warns.append("%s: 근저당 가능 매물 %s이 실거주 가능 최저가 %s보다 낮음 — 제외 대상(세안고 등)이 아닌지 확인" % (tag, eok(mp), eok(p)))
    lim = v.get("loan_limit")
    if lim is None or (isinstance(lim, str) and not lim.strip()):
        lim = MG_NONE
    if not isinstance(lim, str):
        errs.append("%s: seller_mortgage.loan_limit은 문자열(없으면 '%s')" % (tag, MG_NONE)); return None
    note = v.get("note")
    if not isinstance(note, str) or not note.strip():
        errs.append("%s: seller_mortgage.note(매물 설명 원문 근거)가 필요함" % tag); return None
    # 2026-12-15 기준(종민님: "전세 안고는 안돼. 집주인대출 형태여야만 해"): 원문 근거(note)에 세안고·전세·월세/임대 안고·임대차 승계·근저당/대출 승계 문구가 있으면
    # 집주인 대출 형태로 볼 수 없으므로 그 레코드만 버리고(행은 그대로) 경고한다.
    why = mortgage_reject_reason(note) if isinstance(note, str) else None
    if why:
        warns.append("%s: seller_mortgage 버림 — 원문 근거에 '%s' 문구(전세안고·승계 등은 집주인 대출 형태가 아님). 행은 그대로 두고 근저당 칸만 비움" % (tag, why))
        r["seller_mortgage"] = None
        return None
    r["seller_mortgage"] = {"price_manwon": mp, "loan_limit": lim.strip(), "note": note.strip()}
    return r["seller_mortgage"]

def check_fields(tag, r, errs, warns, prev, deal, accept, require_rule=False):
    apply_aliases(tag, r, errs)
    hc = r.get("header_count")
    if not isinstance(hc, int) or isinstance(hc, bool) or hc < 0:
        errs.append("%s: header_count가 0 이상 정수가 아님(%r)" % (tag, hc)); return
    p = r.get("lowest_ask_manwon"); p2 = r.get("second_price_manwon"); k = r.get("count_at_lowest")
    check_mortgage(tag, r, p if isinstance(p, int) and not isinstance(p, bool) else None, hc, errs, warns)
    if require_rule:
        if "excluded_listings" not in r or r.get("excluded_listings") is None:
            errs.append("%s: 2026-12-05부터 excluded_listings 목록이 필요함(없으면 [])" % tag)
        if "abnormal_low" not in r or r.get("abnormal_low") is None:
            errs.append("%s: 2026-12-05부터 abnormal_low가 필요함(해당 없으면 false)" % tag)
    ex = check_excluded(tag, r, hc, errs, warns)
    if require_rule and ex is None and "excluded_listings" in r and r.get("excluded_listings") is not None:
        pass
    if hc == 0:
        if p is not None:
            errs.append("%s: 매물 0건인데 최저가 %r" % (tag, p))
        if ex:
            errs.append("%s: 매물 0건인데 제외 목록이 있음" % tag)
        check_abnormal(tag, r, p, p2, errs, warns)
        return
    if p is None:
        if not ex:
            errs.append("%s: 최저가가 없는데 제외 목록도 없음(실거주 가능 매물이 0건이면 제외 카드를 모두 적기)" % tag)
        check_abnormal(tag, r, p, p2, errs, warns)
        return
    if not check_price(tag, "lowest_ask_manwon", p, errs):
        return
    if p2 is not None and (not isinstance(p2, int) or p2 < p):
        errs.append("%s: second_price_manwon(%r)이 최저가보다 작거나 정수가 아님" % (tag, p2))
    if p2 is not None and isinstance(p2, int) and p2 > p * RATIO:
        errs.append("%s: 두 번째 가격 %d이 최저가의 %.0f배 초과(단위 확인)" % (tag, p2, RATIO))
    if not isinstance(k, int) or k < 1 or k > hc:
        errs.append("%s: count_at_lowest(%r)는 1~header_count(%d) 정수여야 함" % (tag, k, hc))
    if ex is not None and isinstance(k, int) and k + len(ex) > hc:
        warns.append("%s: 최저가 매물 %d + 제외 %d가 매물 수(%d)보다 많음 — 묶음 안 개별 매물을 센 경우일 수 있음" % (tag, k, len(ex), hc))
    for f in ("lowest_dong", "lowest_type", "lowest_floor", "second_dong", "second_type", "second_floor"):
        if r.get(f) is not None and not isinstance(r.get(f), str):
            errs.append("%s: %s는 문자열" % (tag, f))
    if p2 is not None and require_rule and not (r.get("second_dong") or r.get("second_type") or r.get("second_floor")):
        warns.append("%s: 다음 가격(second_price)의 동·타입·층이 없음" % tag)
    check_abnormal(tag, r, p, p2, errs, warns)
    ok = accept
    for what, ref in (("직전 기록", prev), ("최근 실거래", deal)):
        if not ref:
            continue
        ratio = p / ref[1]
        if ratio > RATIO or ratio < 1 / RATIO:
            msg = "%s: 최저가 %s가 %s(%s %s)의 %.2f배 — 10배 단위 오류 의심" % (tag, eok(p), what, ref[0], eok(ref[1]), ratio)
            (warns if ok else errs).append(msg + (" [--accept-outlier로 허용]" if ok else " (화면 재확인 후 --accept-outlier)"))
        elif what == "직전 기록" and abs(ratio - 1) > 0.15:
            warns.append("%s: 직전 기록 대비 %+.1f%% (%s → %s) — 큰 변동, 화면 확인 권장" % (tag, (ratio - 1) * 100, eok(ref[1]), eok(p)))

def validate(day, targets, main_rows, extra_rows, accept=(), series84=True):
    errs, warns = [], []
    date = day.get("date") if isinstance(day, dict) else None
    if not isinstance(date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        return ["date 형식(YYYY-MM-DD) 오류: %r" % (date,)], warns, None
    try:
        dd = datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        return ["없는 날짜: %s" % date], warns, None
    nk = now_kst()
    if dd.date() > nk.date():
        errs.append("미래 날짜 %s (지금 %s KST)" % (date, nk.strftime("%Y-%m-%d %H:%M")))
    if not series84 and date < RULE_FROM:
        errs.append("59㎡ 일일 호가는 %s부터(실거주 제외 규칙이 처음부터 적용)" % RULE_FROM)
    reads = day.get("reads")
    if not isinstance(reads, list):
        return errs + ["reads가 목록이 아님"], warns, None
    tmap = {t["complex_id"]: t for t in targets["targets"]}
    def is_pending(t):
        # ask_off_84: 매물이 계속 0건이라 읽기에서 뺀 84 슬롯(2026-12-27). 없어도 되고, 들어와도 거부하지 않음.
        return bool(t.get("ask_off_84")) or bool(t.get("naver_pending") and not (t.get("filtered_url") or t.get("naver_id")))
    def is_required(t):
        if is_pending(t):
            return False
        rf = t.get("required_from")
        return not (isinstance(rf, str) and date < rf)
    required = {c for c, t in tmap.items() if is_required(t)}
    pending = {c for c, t in tmap.items() if is_pending(t)}
    not_yet = {c for c, t in tmap.items() if not is_pending(t) and not is_required(t)}
    seen = {}
    for i, r in enumerate(reads):
        cid = r.get("complex_id") if isinstance(r, dict) else None
        if cid not in tmap:
            errs.append("%d번째: 알 수 없는 complex_id %r" % (i + 1, cid)); continue
        if cid in seen:
            errs.append("%s: 같은 파일에 두 번" % cid); continue
        seen[cid] = r
    miss = [c for c in required if c not in seen]
    if miss:
        errs.append("%d개 단지 누락(%d/%d): %s" % (len(miss), len(seen), len(required), ", ".join(miss)))
    skip_p = [c for c in pending if c not in seen]
    if skip_p:
        warns.append("네이버 id·URL이 아직 없는 단지 %d개는 이번 파일에 없어 건너뜀: %s (재확인 때 채우면 필수)" % (len(skip_p), ", ".join(skip_p)))
    skip_n = [c for c in not_yet if c not in seen]
    if skip_n:
        warns.append("required_from 이전이라 이번 날짜에 없어도 되는 단지 %d개: %s" % (len(skip_n), ", ".join(skip_n)))
    have = {(r["date"], r["complex_id"]) for r in main_rows}
    dup = [c for c in seen if (date, c) in have]
    if dup:
        errs.append("이미 %s에 기록된 단지 %d개(추가 전용): %s" % (date, len(dup), ", ".join(dup)))
    prev_main = last_values([r for r in main_rows if r["date"] < date], lambda r: r["complex_id"])
    prev_x = last_values([r for r in extra_rows if r["date"] < date], lambda r: (r["complex_id"], r["extra_key"]))
    deals = latest_deals(series84)
    limit = nk + timedelta(minutes=10)
    for cid, r in seen.items():
        ra = r.get("read_at")
        m = re.fullmatch(r"(\d{4}-\d{2}-\d{2}) (\d{2}):(\d{2}) KST", ra or "")
        if not m:
            errs.append("%s: read_at 형식은 'YYYY-MM-DD HH:MM KST' (%r)" % (cid, ra))
        else:
            if m.group(1) != date:
                errs.append("%s: read_at 날짜 %s ≠ 파일 날짜 %s" % (cid, m.group(1), date))
            if datetime.strptime(ra[:16], "%Y-%m-%d %H:%M") > limit:
                errs.append("%s: read_at %s가 지금(%s KST)보다 늦음 — 실제 읽은 시각만 적기" % (cid, ra, nk.strftime("%H:%M")))
        check_fields(cid, r, errs, warns, prev_main.get(cid), deals.get(cid), cid in accept, require_rule=(date >= RULE_FROM or not series84))
        xs = r.get("extras") or {}
        want = {x["key"] for x in tmap[cid].get("extra_reads", [])}
        for k in xs:
            if k not in want:
                errs.append("%s: 설정에 없는 extras 키 %r" % (cid, k))
        for k in want:
            if k not in xs:
                warns.append("%s: 참고 읽기 %s 없음(본 시리즈는 반영)" % (cid, k))
        for k, x in xs.items():
            if k in want:
                check_fields("%s/%s" % (cid, k), x, errs, warns, prev_x.get((cid, k)), None, cid in accept, require_rule=(date >= RULE_FROM))
    return errs, warns, seen

def fmt(v):
    return "" if v is None else str(v)

def pack_value(col, v, post_rule):
    if col == "seller_mortgage":
        if v is None or v == "" or v is False:
            return ""
        if isinstance(v, str):
            return v
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    if col == "excluded_listings":
        if v is None or v == "":
            return "[]" if post_rule else ""
        if isinstance(v, str):
            return v
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    if col == "abnormal_low":
        if v is None or v == "":
            return "false" if post_rule else ""
        if isinstance(v, str):
            return v
        if v is False:
            return "false"
        if v is True:
            return json.dumps({"flag": True}, ensure_ascii=False, separators=(",", ":"))
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    return fmt(v)

def ensure_cols(path, cols):
    if not os.path.exists(path):
        return
    rows = read_csv(path)
    with open(path, encoding="utf-8-sig", newline="") as f:
        header = next(csv.reader(f), [])
    if header == cols:
        return
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})
    os.replace(tmp, path)

def write_all(path, cols, rows, post_rule_dates=()):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for r in rows:
            post = r.get("date", "") >= RULE_FROM or r.get("date", "") in post_rule_dates
            w.writerow([pack_value(c, r.get(c), post) if c in ("excluded_listings", "abnormal_low", "seller_mortgage") else fmt(r.get(c)) for c in cols])
    os.replace(tmp, path)

def append_rows(path, cols, rows, post_rule=False):
    ensure_cols(path, cols)
    old = ""
    if os.path.exists(path):
        old = open(path, encoding="utf-8-sig", newline="").read()
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    if not old.strip():
        w.writerow(cols)
    for r in rows:
        w.writerow([pack_value(c, r.get(c), post_rule) if c in ("excluded_listings", "abnormal_low", "seller_mortgage") else fmt(r.get(c)) for c in cols])
    if old and not old.endswith("\n"):
        old += "\n"
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        f.write(old + buf.getvalue())
    os.replace(tmp, path)

def main59(a, targets, day):
    """59㎡대 일일 호가: 검증(84와 같은 규칙) → data/naver_asks_daily59.csv 추가 → 빌드 → 게시 목록(3파일).
    --weekly59와 data/naver_weekly59/ 경로는 그대로 받아 같은 일을 한다(호환)."""
    t59 = targets59(targets)
    src_csv = resolve_csv59()
    if src_csv == CSV59_LEGACY and CSV59 == CSV59_CANON and not os.path.exists(CSV59):
        os.makedirs(os.path.dirname(CSV59), exist_ok=True)
        import shutil
        shutil.copy2(src_csv, CSV59)
    ensure_cols(CSV59, COLS)
    main_rows = read_csv(CSV59)
    date_early = day.get("date") if isinstance(day, dict) else None
    if a.replace and date_early:
        main_rows = [r for r in main_rows if r.get("date") != date_early]
    errs, warns, seen = validate(day, t59, main_rows, [], set(a.accept_outlier), series84=False)
    for w_ in warns:
        print("주의:", w_)
    if errs:
        print("거부: %d건 — 아무것도 쓰지 않았어요." % len(errs))
        for e in errs:
            print("  -", e)
        return 2
    date = day["date"]
    order = [t["complex_id"] for t in t59["targets"] if t["complex_id"] in seen]
    rows = [{**{c: seen[cid].get(c) for c in COLS if c not in ("date", "complex_id", "source")}, "date": date, "complex_id": cid, "source": SOURCE}
            for cid in order]
    print("검증 통과(59㎡ 일일): %s · %d개 단지%s" % (date, len(rows), " (--replace)" if a.replace else ""))
    if a.dry_run:
        return 0
    if a.replace:
        write_all(CSV59, COLS, main_rows + rows)
    else:
        append_rows(CSV59, COLS, rows, post_rule=True)
    arch_dir = os.path.join(DATA, "naver_daily59")
    os.makedirs(arch_dir, exist_ok=True)
    arch = os.path.join(arch_dir, date + ".json")
    if os.path.abspath(a.day_json) != os.path.abspath(arch):
        json.dump(day, open(arch, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # 예전 경로에 원본이 없고 입력도 거기가 아니면 호환용으로 복사하지 않음(새 경로가 기준).
    # 입력이 예전 경로여도 새 경로에 이미 썼으면 충분.
    print("추가 완료:", os.path.relpath(CSV59, HERE), "+%d" % len(rows))
    write_notes(date, "59", [seen[cid] for cid in order], main_rows, t59, replace=a.replace)
    if a.no_build:
        return 0
    sys.path.insert(0, HERE)
    import update_complexes as U
    rc = U.cmd_build(json.load(open(U.CFG, encoding="utf-8")))
    if rc not in (0,):
        print("빌드 실패(rc=%d) — CSV는 추가됐고 기존 complexes.html은 그대로예요." % rc); return 3
    notes = os.path.join(DATA, "notes_log.csv")
    man = {"date": date, "push_files": [
        {"path": "complexes.html", "box_path": os.path.join(HERE, "complexes.html")},
        {"path": "complexes-src/data/naver_asks_daily59.csv", "box_path": CSV59},
        {"path": "complexes-src/data/naver_daily59/%s.json" % date, "box_path": arch},
        {"path": "complexes-src/data/notes_log.csv", "box_path": notes}],
        "commit_message": "네이버 59㎡ 호가 %s (%d개 단지)" % (date, len(rows)),
        "note": "매일 84 일일 4파일과 합치면 중복(complexes.html)을 빼 7개 → push_files 2회(4+3). 1회차: complexes.html, naver_asks_daily.csv, naver_asks_daily_extra.csv, naver_daily/<date>.json. 2회차: naver_asks_daily59.csv, naver_daily59/<date>.json, notes_log.csv."}
    json.dump(man, open(os.path.join(DATA, "naver_daily59_push_manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("게시 목록: data/naver_daily59_push_manifest.json ($file 4개, 59만 다시 올릴 때). 매일 84와 합치면 7파일 → 4+3.")
    return 0

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("day_json")
    ap.add_argument("--daily59", action="store_true", help="59㎡대 일일 호가 파일(data/naver_daily59/YYYY-MM-DD.json)")
    ap.add_argument("--weekly59", action="store_true", help="--daily59와 같음(예전 이름, 그대로 동작)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--accept-outlier", action="append", default=[])
    ap.add_argument("--replace", action="store_true", help="같은 날짜 행이 있으면 지우고 이 파일로 교체(재확인용)")
    a = ap.parse_args(argv)
    targets = json.load(open(TARGETS, encoding="utf-8"))
    try:
        day = json.load(open(a.day_json, encoding="utf-8"))
    except Exception as e:
        print("읽기 실패:", e); return 2
    if a.daily59 or a.weekly59:
        return main59(a, targets, day)
    ensure_cols(CSV_MAIN, COLS); ensure_cols(CSV_EXTRA, XCOLS)
    main_rows, extra_rows = read_csv(CSV_MAIN), read_csv(CSV_EXTRA)
    date_early = day.get("date") if isinstance(day, dict) else None
    if a.replace and date_early:
        main_rows = [r for r in main_rows if r.get("date") != date_early]
        extra_rows = [r for r in extra_rows if r.get("date") != date_early]
    errs, warns, seen = validate(day, targets, main_rows, extra_rows, set(a.accept_outlier))
    for w_ in warns:
        print("주의:", w_)
    if errs:
        print("거부: %d건 — 아무것도 쓰지 않았어요." % len(errs))
        for e in errs:
            print("  -", e)
        return 2
    date = day["date"]
    order = [t["complex_id"] for t in targets["targets"] if t["complex_id"] in seen]
    rows, xrows = [], []
    for cid in order:
        r = seen[cid]
        rows.append({**{c: r.get(c) for c in COLS if c not in ("date", "complex_id", "source")}, "date": date, "complex_id": cid, "source": SOURCE})
        for k, x in (r.get("extras") or {}).items():
            xrows.append({**{c: x.get(c) for c in XCOLS if c not in ("date", "complex_id", "extra_key", "source")},
                          "date": date, "complex_id": cid, "extra_key": k, "source": SOURCE, "read_at": x.get("read_at") or r.get("read_at")})
    print("검증 통과: %s · %d개 단지 · 참고 읽기 %d건%s" % (date, len(rows), len(xrows), " (--replace)" if a.replace else ""))
    if a.dry_run:
        return 0
    post = date >= RULE_FROM
    if a.replace:
        write_all(CSV_MAIN, COLS, main_rows + rows)
        # extras: keep other dates, replace this date
        write_all(CSV_EXTRA, XCOLS, extra_rows + xrows)
    else:
        append_rows(CSV_MAIN, COLS, rows, post_rule=post)
        if xrows:
            append_rows(CSV_EXTRA, XCOLS, xrows, post_rule=post)
    arch = os.path.join(DATA, "naver_daily", date + ".json")
    if os.path.abspath(a.day_json) != os.path.abspath(arch):
        os.makedirs(os.path.dirname(arch), exist_ok=True)
        json.dump(day, open(arch, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("추가 완료:", os.path.relpath(CSV_MAIN, HERE), "+%d" % len(rows), "|", os.path.relpath(CSV_EXTRA, HERE), "+%d" % len(xrows))
    write_notes(date, "84", [seen[cid] for cid in order], main_rows, targets, replace=a.replace)
    if a.no_build:
        return 0
    sys.path.insert(0, HERE)
    import update_complexes as U
    rc = U.cmd_build(json.load(open(U.CFG, encoding="utf-8")))
    if rc not in (0,):
        print("빌드 실패(rc=%d) — CSV는 추가됐고 기존 complexes.html은 그대로예요." % rc); return 3
    man = {"date": date, "push_files": [
        {"path": "complexes.html", "box_path": os.path.join(HERE, "complexes.html")},
        {"path": "complexes-src/data/naver_asks_daily.csv", "box_path": CSV_MAIN},
        {"path": "complexes-src/data/naver_asks_daily_extra.csv", "box_path": CSV_EXTRA},
        {"path": "complexes-src/data/naver_daily/%s.json" % date, "box_path": arch}],
        "commit_message": "네이버 호가 %s (%d개 단지)" % (date, len(rows))}
    json.dump(man, open(os.path.join(DATA, "naver_push_manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("게시 목록: data/naver_push_manifest.json (push_files 1회, $file 4개). 같은 날 59㎡ 호가·특이사항 로그가 있으면 합쳐 7파일 → 4+3.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
