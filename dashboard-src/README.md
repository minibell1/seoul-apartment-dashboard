# 서울·수도권 아파트 가격 대시보드 — 소스 (`dashboard-src/`)

게시 주소: https://minibell1.github.io/seoul-apartment-dashboard/ (저장소 루트 `index.html`).
이 폴더는 그 페이지를 다시 만들고 매주 갱신하는 원본입니다. **Pages에는 게시되지 않습니다**
(워크플로 `.github/workflows/pages.yml`이 `index.html`·`complexes.html`·`data/`만 `_site`로 복사).

## 구성
| 파일 | 역할 |
|---|---|
| `rone_fetch.py` | R-ONE 수집기(표준 라이브러리만). 종민님 Mac `~/.grokbot-rone/rone_fetch.py`와 같은 파일 |
| `build_data.py` | `raw/*.json` → `data/dashboard_data.json`(검증·압축) |
| `ecos_fetch.py`, `build_rates.py` | 한국은행 ECOS 금리 4종 + 기준금리 일별 결정일 → `data/rates_data.json` (키 없으면 `sample`) |
| `build_html.py` | `src/`(style.css·body.html·app.js) + 자료 + 글꼴 부분집합 → 단일 HTML |
| `make_publish.py` | `publish/`(index.html·README.md·data/status.json·PUBLISH.json) |
| `update.py` | 전체 파이프라인(병합·검증·변경 감지·생성·원자적 교체·상태 기록) |
| `push_payload.py` | UPDATED 뒤 push_files 1회용 `publish/push_payload.json` 생성(PUBLISHING.md 5단계) |
| `analyze_rates.py` | (참고) 상관 분석 → `data/rate_analysis.json` |
| `src/` | 화면 템플릿. 대표단지 링크(`a.xlink` → `./complexes.html`)와 `.xlink` CSS 포함 |
| `data/` | 현재 게시본의 자료(가격 57개 지역 2012-05-07~, 월 평균가격, 금리) |
| `raw_rates/` | 마지막 ECOS 원자료(작음, `--rates-raw`로 재현용) |
| `tests/` | 아래 검사 |

저장소에 **없는 것**(재생성/내려받기): `raw/`(R-ONE 원자료 2MB — Mac에서 다시 받음), `fonts/PretendardVariable.woff2`(2MB), `versions/`, `screens/`, `publish/`(만들어짐).

## 새 컴퓨터에서 복구
```bash
mkdir -p /workspace/seoul-dashboard && cd /workspace/seoul-dashboard
# 1) 저장소의 dashboard-src/ 내용을 여기로 (커넥터 get_file_contents 또는 git clone 후 복사)
# 2) 도구
pip install fonttools brotli playwright      # 브라우저는 시스템 Chrome(/usr/bin/google-chrome)을 자동 사용, 없으면: python3 -m playwright install chromium
# 3) 글꼴 원본(없으면 build_html.py가 자동으로 받음, md5 302ec55f5b4320354ec6b35a53dead87)
mkdir -p fonts && curl -L -o fonts/PretendardVariable.woff2 https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/variable/woff2/PretendardVariable.woff2
# 4) 원자료: Mac의 ~/.grokbot-rone/raw/{weekly,monthly,meta}_raw.json 을 raw/ 로 복사(CopyToBox)
# 5) 현재 HTML·게시 묶음 재생성 후 검사
python3 build_html.py && python3 make_publish.py
python3 tests/test_pipeline.py && python3 tests/ui_smoke.py
```
`data/`와 `src/`로 다시 만든 페이지는 게시본과 자료·CSS·HTML·JS가 바이트 단위로 같습니다(글꼴 부분집합만 fontTools 버전에 따라 바이트가 다를 수 있고 글리프 목록은 같음).

## 주간 갱신 (금 09:00 KST 루틴)
1. Mac(e5abf1a9…): `cd ~/.grokbot-rone && python3 rone_fetch.py raw` (3~4분)
2. `raw/weekly_raw.json`, `raw/monthly_raw.json`, `raw/meta_raw.json` → 박스 `/workspace/seoul-dashboard/raw_new/` (CopyToBox 3회)
3. 박스: `cd /workspace/seoul-dashboard && python3 update.py --raw-dir raw_new` (ECOS 포함 약 2~3분)
4. `publish/data/status.json`(= 루트 `status.json`)의 `status`:
   - `UPDATED` → `python3 push_payload.py` 후 push_files 1회(PUBLISHING.md), 게시 확인, `summary`로 알림
   - `NO_CHANGE` → 아무것도 안 함(알림 없음)
   - `FAILED` → 기존 자료·HTML·`publish/index.html` 그대로. `stage`/`error`를 보고
   - 종료 코드: 0 UPDATED/NO_CHANGE · 2 수집 · 3 검증 · 4 저장 실패

### update.py 규칙
- **병합**: 원자료는 매번 전체 시계열. 같은 기준시점이면 새 값이 기존 값을 덮어씀(공식 수정 수용, `merge.revised_points`), 새 원자료에 없는 과거 주만 기존 값으로 채움.
- **서로 다른 기준시점은 절대 잇지 않음**: 기준시점 이름이 바뀌었거나 겹치는 지수 값이 일제히(중앙값 0.2% 초과) 달라졌으면 재기준으로 보고, 새 원자료가 기존 기간을 모두 덮을 때만 전체 교체. 아니면 FAILED.
- 최신 기준일·월간 기준월이 기존보다 이전이면(오래된 원자료) FAILED. 기존 지역이 빠져도 FAILED.
- **금리**: ECOS 실패는 가격 갱신을 막지 않음(`rates.status=FAILED`, 기존 금리 유지). 기준금리 일별 최신일만 늘어난 경우(`MINOR`)는 그것만으로 재게시하지 않고 가격 갱신 때 함께 반영.
- **음영**(인상기·동결)은 HTML의 `risingBands()`가 내장 금리로 매번 계산 → 금리가 바뀌면 자동 재계산. `tests/verify_bands.py`가 ECOS 일별 원자료로 독립 재계산해 대조.
- 생성 HTML 검사: 내장 자료 = 생성 자료, 대표단지 링크·CSS 존재, 1440/390px 헤드리스 로드 오류 0(`--no-browser-check`로 생략).
- 모든 산출물은 임시 폴더에서 만들고 검증 후 교체, 교체 도중 실패하면 백업으로 되돌림. 이전 자료는 `data/archive/`, 생성본은 `versions/`.
- 같은 입력으로 다시 돌리면 `NO_CHANGE`(파일 그대로). 글꼴 부분집합도 결정적이라 같은 입력 → 같은 HTML.
- 옵션: `--rates-raw <ecos_raw.json>` `--skip-rates` `--force` `--no-browser-check`. 환경변수 `ECOS_KEY`(개인 키, 선택).

## 검사
| 명령 | 내용 | 시간 |
|---|---|---|
| `python3 tests/test_pipeline.py` | 자료 무결성 + 임시 사본에서 멱등(NO_CHANGE)·새 주·공식 수정·과거 주 누락·재기준(부분 거부/전체 교체)·실패 시 파일 보존·금리 실패 분리 | ~10초 |
| `python3 tests/ui_smoke.py [파일|URL]` | 1440·390px: 오류 0, 기준일, 차트·음영, 상세 영역(차트 밖·고정 높이), 금리 패널, 연속 패널, 비교표, 히트맵, 대표단지 링크, 가로 넘침 | ~10초 |
| `python3 tests/verify.py` | 화면 계산값을 `raw/` 원자료로 재계산해 대조(68) — `raw/`가 현재 자료와 같아야 함 | ~2분 |
| `python3 tests/verify_rates.py`, `verify_bands.py` | 금리 패널·상관·음영 구간(ECOS 일별 원자료로 독립 재계산) | ~1분 |
| `python3 tests/verify_import.py` | CSV 불러오기(전부 아니면 전무·확인 단계·검토자 사례). 사례 파일은 `tests/fixtures_csv.tgz.b64`에서 자동 복원 | ~1분 |
`verify.py`·`verify_import.py`는 2026-11-23 자료 기준으로 만든 사례가 섞여 있어, 자료가 갱신된 뒤에는 일부 기대값이 맞지 않을 수 있습니다. 주간 루틴에는 `test_pipeline.py`·`ui_smoke.py`를 씁니다.

## 출처
한국부동산원 R-ONE (주) 매매가격지수 `T244183132827305`, (월) 평균매매가격_아파트 `A_2024_00060`(천원) · 한국은행 ECOS 722Y001·121Y006·721Y001.
R-ONE은 해외망(이 박스)에서 접속이 끊겨 Mac에서 수집합니다. ECOS는 박스에서 `sample` 키로 됩니다.
