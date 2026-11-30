#!/usr/bin/env python3
"""data/dashboard_data.json + src/* → Seoul_Apartment_Dashboard.html (완전 독립형, 외부 의존 없음)."""
import json, os, sys, base64, io
HERE = os.path.dirname(os.path.abspath(__file__))
def rates_for_font(rp):
    rp = rp or os.path.join(HERE, "data", "rates_data.json")
    if not os.path.exists(rp): return ""
    r = json.load(open(rp, encoding="utf-8")); return [[v.get("name",""),v.get("short",""),v.get("detail",""),v.get("unit","")] for v in r["series"].values()]
def embed_font(text):
    cache = os.path.join(HERE, "fonts", "Pretendard-subset.woff2")
    try:
        data = _subset(text); open(cache, "wb").write(data)
    except Exception as ex:  # fontTools/brotli가 없는 환경: 마지막으로 만든 부분 글꼴 재사용
        if not os.path.exists(cache): raise
        print("글꼴 부분집합 생성 실패, 캐시 사용:", ex, file=sys.stderr); data = open(cache, "rb").read()
    b64 = base64.b64encode(data).decode()
    return ('@font-face{font-family:"Pretendard Variable";font-weight:45 920;font-style:normal;font-display:swap;'
            'src:url(data:font/woff2;base64,' + b64 + ') format("woff2");}')
FONT_URL = "https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/variable/woff2/PretendardVariable.woff2"
FONT_MD5 = "302ec55f5b4320354ec6b35a53dead87"   # Pretendard v1.3.9 Variable (SIL OFL 1.1), 2,057,688 bytes
def ensure_font():
    """원본 글꼴(2MB, 저장소에는 올리지 않음)이 없으면 내려받아 md5 확인 후 fonts/에 저장."""
    src = os.path.join(HERE, "fonts", "PretendardVariable.woff2")
    if os.path.exists(src): return src
    import urllib.request, hashlib
    os.makedirs(os.path.dirname(src), exist_ok=True)
    data = urllib.request.urlopen(urllib.request.Request(FONT_URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
    if hashlib.md5(data).hexdigest() != FONT_MD5: raise RuntimeError("내려받은 Pretendard 글꼴 md5 불일치")
    open(src + ".tmp", "wb").write(data); os.replace(src + ".tmp", src)
    return src
def _subset(text):
    from fontTools import subset
    from fontTools.ttLib import TTFont
    src = ensure_font()
    extra = "‘’“”·…–—•▲▼▴▾↑↓＝≥≤†×→←ⓘ⚠※①②③④⑤·％"
    chars = set(text) | set(chr(c) for c in range(0x20, 0x7F)) | set(extra)
    # 한글 범위는 화면 문구 + 지역명 + 흔히 쓰는 안내 문구에 나오는 글자만(나머지는 시스템 글꼴로 대체)
    f = TTFont(src, recalcTimestamp=False)
    opt = subset.Options(); opt.flavor = "woff2"; opt.layout_features = ["*"]; opt.name_IDs = ["*"]; opt.notdef_outline = True
    sub = subset.Subsetter(opt); sub.populate(unicodes=sorted(ord(c) for c in chars if ord(c) >= 0x20)); sub.subset(f)
    buf = io.BytesIO(); f.flavor = "woff2"; f.save(buf)
    return buf.getvalue()
def build(data_path, out_path, rates_path=None):
    data = json.load(open(data_path, encoding="utf-8"))
    css = open(os.path.join(HERE,"src","style.css"),encoding="utf-8").read()
    body = open(os.path.join(HERE,"src","body.html"),encoding="utf-8").read()
    js = open(os.path.join(HERE,"src","app.js"),encoding="utf-8").read()
    blob = json.dumps(data, ensure_ascii=False, separators=(",",":")).replace("<","\\u003c")
    rp = rates_path or os.path.join(HERE, "data", "rates_data.json")
    rates = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else None
    rblob = json.dumps(rates, ensure_ascii=False, separators=(",",":")).replace("<","\\u003c") if rates else "null"
    font_css = embed_font(css + body + js + json.dumps([[r.get("n",""),r.get("path",""),r.get("note","")] for r in data["regions"]], ensure_ascii=False) + json.dumps(data.get("weekly",{}),ensure_ascii=False) + json.dumps(data.get("monthly",{}),ensure_ascii=False) + json.dumps(rates_for_font(rates_path), ensure_ascii=False))
    w, m = data["weekly"], data["monthly"]
    html = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>서울·수도권 아파트 가격 대시보드 · 주간 {w['last']} 기준</title>
<meta name="description" content="한국부동산원 주간 아파트 매매가격지수({w['first']}~{w['last']}, {w['count']}개 관측일)와 월간 평균매매가격({m['month_label']}) 기반 대시보드">
<!-- 글꼴: Pretendard Variable(SIL OFL 1.1, orioncactus/pretendard v1.3.9)을 이 화면에 쓰이는 글자만 추려 파일 안에 내장. 외부 연결 없음 -->
<style>
{font_css}
{css}
</style>
</head>
<body>
<!--
  출처와 갱신 절차
  - 주간: 한국부동산원 R-ONE (주) 매매가격지수 T244183132827305 ({w.get('base','')})
  - 월간: 한국부동산원 R-ONE (월) 평균매매가격_아파트 A_2024_00060 (단위 천원)
  - 자동 갱신: update.py (R-ONE 조회 → 검증 → 이 파일 재생성). 수동 갱신: 화면 하단 '자료 관리'에서 공식 CSV 불러오기.
  - 이미 내려받은 사본은 자동으로 바뀌지 않습니다.
-->
{body}
<script id="dashboard-data" type="application/json">{blob}</script>
<script id="rates-data" type="application/json">{rblob}</script>
<script>
{js}
</script>
</body>
</html>
"""
    tmp = out_path + ".tmp"
    open(tmp,"w",encoding="utf-8").write(html); os.replace(tmp,out_path)
    return out_path
if __name__ == "__main__":
    p = build(sys.argv[1] if len(sys.argv)>1 else os.path.join(HERE,"data","dashboard_data.json"),
              sys.argv[2] if len(sys.argv)>2 else os.path.join(HERE,"Seoul_Apartment_Dashboard.html"))
    print(p, os.path.getsize(p))
