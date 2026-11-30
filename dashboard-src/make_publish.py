#!/usr/bin/env python3
"""게시용 파일 묶음 생성: publish/index.html, publish/README.md, publish/data/status.json (+ publish/PUBLISH.json 매니페스트).
update.py가 UPDATED일 때 자동 호출. 단독 실행도 가능: python3 make_publish.py
게시(푸시)는 MCP 커넥터(user-GitHub-xai push_files)로 별도 수행 — 절차는 PUBLISHING.md 참고."""
import json, os, shutil, datetime
HERE = os.path.dirname(os.path.abspath(__file__)); PUB = os.path.join(HERE, "publish")
KST = datetime.timezone(datetime.timedelta(hours=9))
OWNER, REPO = "minibell1", "seoul-apartment-dashboard"
def build(pub=None, data_path=None, rates_path=None, html_path=None, extra=None):
    """pub(기본 publish/)에 게시 묶음을 만든다. update.py는 임시 폴더에 만든 뒤 한꺼번에 교체한다.
    extra: data/status.json에 덧붙일 실행 결과(status, summary 등)."""
    pub = pub or PUB
    d = json.load(open(data_path or os.path.join(HERE, "data", "dashboard_data.json"), encoding="utf-8")); w, m = d["weekly"], d["monthly"]
    rp = rates_path or os.path.join(HERE, "data", "rates_data.json")
    rt = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else None
    os.makedirs(os.path.join(pub, "data"), exist_ok=True)
    shutil.copy2(html_path or os.path.join(HERE, "Seoul_Apartment_Dashboard.html"), os.path.join(pub, "index.html"))
    st = {"weekly_last": w["last"], "weekly_count": w["count"], "scheduled_release": w.get("scheduled_release"),
          "monthly_month": m["month"], "monthly_label": m["month_label"], "fetched_at": d.get("fetched_at"),
          "content_hash": d.get("content_hash"), "published_at": datetime.datetime.now(KST).isoformat(timespec="seconds"),
          "source": "한국부동산원 R-ONE (주) 매매가격지수 / (월) 평균매매가격_아파트",
          "rates_last": rt and rt.get("rates_last"), "rates_daily_last": rt and rt.get("rates_daily_last"), "rates_fetched_at": rt and rt.get("fetched_at"), "rates_source": rt and rt.get("source"),
          "rates_series": rt and {k: {"name": v["name"], "last": v["last"], "stat": v["stat"], "item": v["item"]} for k, v in rt["series"].items()}}
    if extra: st = {**extra, **st}
    json.dump(st, open(os.path.join(pub, "data", "status.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    readme = f"""# 서울·수도권 아파트 가격 흐름 대시보드

서울 25개 구와 수도권·지방 주요 지역(57개)의 아파트 가격 흐름을 장기 시계열로 비교하는 대시보드입니다.

- 보기: https://{OWNER}.github.io/{REPO}/
- 단일 HTML 파일(`index.html`)에 자료와 글꼴이 모두 들어 있어, 내려받아 오프라인에서도 열 수 있습니다.

## 출처
- 금리: 한국은행 경제통계시스템(ECOS) — 기준금리는 결정일 일별 계단(722Y001 일 주기, 상관 계산은 월말 값), 예금은행 주택담보대출 금리 신규취급액 기준(121Y006), 국고채 3년·5년(721Y001, 월평균). 상승기 음영 정의와 상관(참고용, 통계적으로 유의하지 않음)은 페이지 안 설명을 따릅니다.
- 한국부동산원 R-ONE 공식 통계: (주) 매매가격지수(통계표 {w.get('statbl','T244183132827305')}), (월) 평균매매가격_아파트(통계표 {m.get('statbl','A_2024_00060')}, 단위 천원)
- 주간 상승률은 공식 ‘전기대비증감률’을 그대로 사용하고, 누적·4/13/52주 상승률은 지수에서 계산합니다. 실거래가격지수는 쓰지 않습니다.

## 기준일 (현재 게시본)
- 주간 통계 기준일: **{w['last']}** (공표일정상 발표 {w.get('scheduled_release','–')}) · {w['count']}개 관측일
- 월간 평균가격 기준월: **{m['month_label']}**
- 자료 수집: {d.get('fetched_at','–')}
- 금리 보조지표(한국은행 ECOS) 월 자료 기준: **{(rt or {}).get('rates_last','없음')}**{(' · 기준금리 일별 최신 **'+(rt or {}).get('rates_daily_last')+'**') if (rt or {}).get('rates_daily_last') else ''} · 수집 {(rt or {}).get('fetched_at','–')} (가격 통계와 별도로 갱신)
- 상세: `data/status.json`

## 갱신 방식
- 매주 R-ONE 공표(주로 목요일) 이후 수집 → 검증 → 대시보드 재생성 → 이 저장소 `main`에 푸시. 푸시하면 GitHub Actions(`.github/workflows/pages.yml`)가 Pages를 자동 배포합니다.
- 새 자료가 없거나 수집·검증에 실패하면 게시본은 그대로 유지됩니다.
- 페이지 상단의 ‘주간 통계 기준일’이 실제 자료 기준일입니다. (통계 기준일 ≠ 발표일 ≠ 수집일)
- 페이지의 CSV 불러오기·대시보드 저장 기능은 이 주소에서도 작동하며, 불러온 자료는 각자 브라우저(localStorage)에만 저장됩니다.

공개 통계 기반이며 투자 판단의 근거가 아닙니다.
"""
    open(os.path.join(pub, "README.md"), "w", encoding="utf-8").write(readme)
    man = {"owner": OWNER, "repo": REPO, "branch": "main", "message": f"주간 갱신: 기준일 {w['last']}, 평균가격 {m['month']}",
           "files": ["index.html", "README.md", "data/status.json"],
           # 권장: 같은 커밋에 소스 자료도 백업(박스 교체 대비). 로컬 경로 → 저장소 경로
           "source_backup": {"dashboard-src/data/dashboard_data.json": os.path.join(HERE, "data", "dashboard_data.json"),
                             "dashboard-src/data/rates_data.json": os.path.join(HERE, "data", "rates_data.json"),
                             "dashboard-src/data/dashboard_data_validation.txt": os.path.join(HERE, "data", "dashboard_data_validation.txt")}}
    json.dump(man, open(os.path.join(pub, "PUBLISH.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return man
if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False))
