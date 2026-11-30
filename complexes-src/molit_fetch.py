#!/usr/bin/env python3
"""국토교통부 아파트 매매 실거래가 상세 자료(data.go.kr) 수집기 — 표준 라이브러리만 사용(Python 3.8+).

키: 환경변수 MOLIT_API_KEY 또는 --key-file (파일 첫 줄). 키는 절대 출력하지 않으며 로그/오류에서 '***'로 가린다.
저장: <out>/<LAWD>_<YYYYMM>.json  (해당 시군구·계약월의 전체 거래, 정규화 필드)
멱등: 월 파일은 모든 페이지를 받고 totalCount와 건수가 맞을 때만 원자적으로 교체한다. 실패하면 기존 파일 유지.
"""
import argparse, json, os, sys, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

ENDPOINT = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev"
FIELDS = ["aptNm", "aptSeq", "aptDong", "umdNm", "jibun", "excluUseAr", "floor", "dealAmount",
          "dealYear", "dealMonth", "dealDay", "buildYear", "cdealType", "cdealDay", "dealingGbn",
          "rgstDate", "sggCd", "bonbun", "bubun", "landLeaseholdGbn"]
_KEY = None

def redact(s):
    s = str(s)
    if _KEY:
        for v in {_KEY, urllib.parse.quote(_KEY, safe=""), urllib.parse.quote_plus(_KEY)}:
            s = s.replace(v, "***")
    return s

def load_key(path=None):
    k = os.environ.get("MOLIT_API_KEY", "").strip()
    if not k and path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            k = f.readline().strip()
    return k or None

def call(lawd, ym, page, rows=1000, retries=4):
    q = urllib.parse.urlencode({"LAWD_CD": lawd, "DEAL_YMD": ym, "pageNo": page, "numOfRows": rows})
    key = _KEY if "%" in _KEY else urllib.parse.quote(_KEY, safe="")
    url = ENDPOINT + "?serviceKey=" + key + "&" + q
    last = None
    for a in range(retries):
        try:
            req = urllib.request.Request(url, headers={"Accept": "*/*", "User-Agent": "Mozilla/5.0 (apt-dashboard)"})
            with urllib.request.urlopen(req, timeout=40) as r:
                body = r.read().decode("utf-8", errors="replace")
            root = ET.fromstring(body)
            code = (root.findtext(".//resultCode") or root.findtext(".//returnReasonCode") or "").strip()
            msg = (root.findtext(".//resultMsg") or root.findtext(".//returnAuthMsg") or "").strip()
            if code == "03":
                return 0, []
            if code not in ("00", "000"):
                raise RuntimeError("API 오류 code=%s msg=%s" % (code, msg))
            total = int(root.findtext(".//totalCount") or 0)
            items = []
            for it in root.iter("item"):
                d = {f: (it.findtext(f) or "").strip() for f in FIELDS}
                items.append(d)
            return total, items
        except Exception as e:  # noqa
            last = e
            time.sleep(1.5 * (a + 1))
    raise RuntimeError(redact(last))

def fetch_month(lawd, ym, out):
    total, items = call(lawd, ym, 1)
    page = 1
    while len(items) < total:
        page += 1
        t2, more = call(lawd, ym, page)
        if not more:
            break
        items.extend(more)
    if len(items) != total:
        raise RuntimeError("%s %s 건수 불일치 total=%d got=%d" % (lawd, ym, total, len(items)))
    path = os.path.join(out, "%s_%s.json" % (lawd, ym))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"lawd": lawd, "ym": ym, "totalCount": total,
                   "fetched_at": datetime.now().isoformat(timespec="seconds"),
                   "items": items}, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)
    return total

def months(a, b):
    y, m = int(a[:4]), int(a[4:])
    while (y * 100 + m) <= int(b):
        yield "%04d%02d" % (y, m)
        m += 1
        if m > 12:
            y, m = y + 1, 1

def main():
    global _KEY
    ap = argparse.ArgumentParser()
    ap.add_argument("--lawd", required=True, help="쉼표로 구분한 5자리 시군구코드")
    ap.add_argument("--from", dest="frm", default="202001")
    ap.add_argument("--to", default=datetime.now().strftime("%Y%m"))
    ap.add_argument("--out", default="raw_molit")
    ap.add_argument("--key-file")
    ap.add_argument("--skip-existing", action="store_true", help="이미 받은 월 파일은 건너뜀(최근 N개월 제외)")
    ap.add_argument("--refresh-recent", type=int, default=3, help="--skip-existing이어도 최근 N개월은 다시 받음")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    _KEY = load_key(a.key_file)
    if not _KEY:
        print("ERROR: MOLIT_API_KEY 없음"); sys.exit(2)
    os.makedirs(a.out, exist_ok=True)
    ms = list(months(a.frm, a.to))
    recent = set(ms[-a.refresh_recent:]) if a.refresh_recent > 0 else set()
    jobs = []
    for l in a.lawd.split(","):
        for ym in ms:
            p = os.path.join(a.out, "%s_%s.json" % (l, ym))
            if a.skip_existing and os.path.exists(p) and ym not in recent:
                continue
            jobs.append((l, ym))
    ok, fail = 0, []
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(fetch_month, l, ym, a.out): (l, ym) for l, ym in jobs}
        for f in as_completed(futs):
            l, ym = futs[f]
            try:
                f.result(); ok += 1
            except Exception as e:
                fail.append((l, ym, redact(e)))
    summary = {"requested": len(jobs), "ok": ok, "failed": [list(x) for x in fail],
               "finished_at": datetime.now().isoformat(timespec="seconds")}
    with open(os.path.join(a.out, "_fetch_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print(redact(json.dumps({k: (v if k != "failed" else v[:10]) for k, v in summary.items()}, ensure_ascii=False)))
    sys.exit(0 if not fail else 1)

if __name__ == "__main__":
    main()
