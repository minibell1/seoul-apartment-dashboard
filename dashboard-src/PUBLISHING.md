# 게시 절차 (GitHub Pages: https://minibell1.github.io/seoul-apartment-dashboard/)

저장소: https://github.com/minibell1/seoul-apartment-dashboard (public, 브랜치 main, 루트 = 사이트, 원본 소스 = `dashboard-src/`, 대표단지 소스 = `complexes-src/`)

## 1회성 설정 (사용자가 한 번만)
Settings → Pages → **Build and deployment → Source = “GitHub Actions”**.
(커넥터·워크플로 토큰으로는 Pages를 새로 켤 수 없음: `configure-pages enablement`가 "Resource not accessible by integration"으로 실패함.)
켠 뒤에는 `main`에 푸시할 때마다 `.github/workflows/pages.yml`이 자동 배포한다.

## 매주 절차 (루틴, 금 09:00 KST)
1. **수집(Mac)**: `cd ~/.grokbot-rone && python3 rone_fetch.py raw` — Mac(machineId e5abf1a9-c9de-423d-8ac0-8acb73175656)에서만 R-ONE 접속 가능. 실패하면 갱신 중단(기존 게시본 유지).
2. **복사**: Mac `~/.grokbot-rone/raw/weekly_raw.json`, `monthly_raw.json`, `meta_raw.json` → 박스 `/workspace/seoul-dashboard/raw_new/` (CopyToBox, 파일별 1회).
3. **갱신(박스)**: `cd /workspace/seoul-dashboard && python3 update.py --raw-dir raw_new`
   - ECOS 금리는 박스에서 `sample` 키로 함께 받음(약 2분). 금리 실패는 가격 갱신을 막지 않음.
4. **판단**: `publish/data/status.json`의 `status` (루트 `status.json`과 같음)
   - `NO_CHANGE` → 끝(푸시·알림 없음). `FAILED` → 푸시하지 않음, `stage`·`error` 보고(기존 파일 그대로).
   - `UPDATED` → 5로. `summary`(새 기준일·주요 변화·공식 수정 건수·금리 상태)를 알림에 사용.
5. **푸시**: `python3 push_payload.py` → `publish/push_payload.json`(게시 3파일 + `dashboard-src/data/` 백업 3파일, 내용 직접 포함). 그다음 MCP 커넥터 `user-GitHub-xai`의 **push_files** 한 번(커밋 1개, sha 불필요):
   ```
   owner=minibell1, repo=seoul-apartment-dashboard, branch=main,
   message=<publish/PUBLISH.json의 message>,
   files="$file:/workspace/seoul-dashboard/publish/push_payload.json"
   ```
   - 커넥터는 호출 1회에 `$file:` 치환을 **최대 4개**만 허용. 게시 3파일만 올릴 때는 항목별 `{path, content:"$file:…"}` 3개도 되지만, 6파일은 위처럼 배열 전체를 파일 하나로 넘겨야 1커밋이 됨.
   - 주의: 배열 파일 안에 `"$file:…"` 문자열을 넣으면 치환되지 않고 그 글자 그대로 커밋됨(2026-12-01 309d7246에서 실제로 발생, ae22b99e로 바로잡음). `push_payload.py`는 내용을 직접 담으므로 안전.
   - 푸시 후 확인: `raw.githubusercontent.com/.../<커밋 sha>/index.html`의 md5 = `publish/index.html`.
   - `complexes.html`·`complexes-src/`·나머지 `dashboard-src/`는 이 단계에서 건드리지 않음. `--site-only`면 게시 3파일만.
6. **확인**: `actions_list`(list_workflow_runs, workflow pages.yml)로 conclusion=success → 게시 주소 `<title>`의 `주간 <새 기준일> 기준`, `data/status.json`의 `weekly_last`·`status=UPDATED` 확인.
   선택: `python3 tests/ui_smoke.py https://minibell1.github.io/seoul-apartment-dashboard/` (1440·390px, 대표단지 링크 포함).
   - push_files를 못 쓰면: create_or_update_file(path, content, branch=main, sha=get_file_contents로 얻은 현재 blob sha).

## 참고
- 페이지의 CSV 불러오기/대시보드 저장 기능은 호스팅 주소에서도 작동. 불러온 자료는 방문자 브라우저 localStorage(출처 단위)에만 저장되고, 내장 자료가 더 새로워지면 저장분은 자동으로 무시됨.
- 워크플로 파일은 `publish/.github/workflows/pages.yml`에 사본이 있음(저장소에는 이미 푸시됨). 게시 대상은 `index.html`, `complexes.html`, `data/`뿐이라 `dashboard-src/`·`complexes-src/`는 Pages에 나가지 않음.

## 금리 보조지표 (한국은행 ECOS) — 2026-11-29 추가

- 가격 아래 보조 패널에 한국은행 ECOS 공식 금리 4종을 표시합니다: **기준금리**(722Y001, 월말), **예금은행 주택담보대출 금리**(121Y006, 신규취급액 기준), **국고채 3년·5년**(721Y001, 월평균). 기본 표시는 서울 52주 변화율과 상관이 가장 큰 기준금리(★)이고 나머지는 패널 상단에서 선택합니다. 상관은 인과가 아니며 시차(0~12개월)도 일정하지 않습니다.
- 수집: `ecos_fetch.py` → `raw_rates/ecos_raw.json` → `build_rates.py` → `data/rates_data.json` → HTML의 `rates-data` 스크립트 태그. 환경변수 `ECOS_KEY`(ECOS에서 무료 발급)가 있으면 그 키를, 없으면 공개 `sample` 키를 씁니다(호출당 10행 제한이라 페이지를 나눠 받으며 약 1~2분 걸립니다).
- `update.py`는 가격 수집과 별개로 금리를 갱신합니다. **금리 수집이 실패해도 가격 갱신·게시는 그대로 진행**하고 기존 금리를 유지하며, 실패/성공 상태는 `status.json`의 `rates`(및 게시본 `data/status.json`의 `rates_last`)에 따로 기록됩니다. 일부 항목만 실패하면 그 항목만 기존 값을 유지하고, 새 자료의 최신월이 기존보다 이전이면 거부합니다. 가격은 그대로이고 금리만 바뀐 경우에도 HTML을 다시 만들어 게시합니다.
- 옵션: `--skip-rates`(금리 생략), `--rates-raw <ecos_raw.json>`(이미 받은 금리 파일 사용).
- 금리 기준월은 가격 통계 기준일과 다릅니다(한국은행은 월 자료이고 가장 최근 달은 아직 미공표일 수 있음 → 화면에 빗금·"미공표"로 표시, 0으로 채우지 않음).
- 검증: `tests/verify_rates.py`(28개) + 기존 `tests/verify.py`(68), `tests/verify_import.py`(61).


## 상승기 음영 · 결정일 계단 · 상관 표기 수정 (2026-11-29)

- **기준금리**는 ECOS 일 주기(722Y001 D)의 실제 결정일에 계단으로 그립니다. 월말 값을 그 달 1일부터 그리면 인하가 실제보다 일찍 보입니다(예: 2025-02-25 인하를 2월 초부터 2.75%로 표시). 일별 수집이 실패하면 월 대표값으로 표시하고 그렇게 밝힙니다.
- **상승기 음영**: 가격 차트(선 뒤 연한 회색)와 금리 패널에 같은 구간. 기준금리 = 첫 인상 결정일부터 첫 인하 결정 전날까지(동결 포함, 진행 중이면 최신 공표일). 주담대·국고채 = 6개월 변화 > +0.25%p인 달부터 6개월 변화가 음수가 되기 직전 달까지. 음영은 선택한 금리와 시차 설정을 따릅니다. 금리 패널을 끄면 음영도 꺼지고, 별도의 '상승기 음영' 체크박스로도 끌 수 있습니다.
- **상관**: 참고용이며 통계적으로 유의하지 않음(유효표본이 작고 95% 구간이 0을 포함). ★·'최대'·상관 크기 기준 기본 선택은 쓰지 않습니다. 기본 표시는 정책금리인 기준금리입니다. 주 비교는 서울 52주 변화율 ↔ 금리 6/12개월 변화(피어슨·스피어만, 시차 −12~+12 곡선, 비중첩 연간 표본, 시기별 표).
- 상세 수치는 메인 차트 바로 아래(금리 패널 위)로 옮겼습니다. 좁은 화면에서는 금리 패널을 기본으로 접습니다. 시차 목록은 −12~+12개월 매월입니다.
- 파이프라인: `ecos_fetch.py`가 월별 4종과 기준금리 일별 결정일을 받습니다(`ECOS_KEY`가 있으면 사용, 없으면 sample 키, 호출당 10행). 일별 실패는 금리 갱신을 일부만 실패로 기록하고 월 자료는 유지합니다.

## 인상기·동결 음영과 상관 표기 다듬기 (2026-11-29, 3차 검토)

- 기준금리 음영을 인상기(첫 인상~마지막 인상, 더 진함)와 동결(긴축 유지: 그 다음날~첫 인하 전날, 더 연함)로 나눕니다.
- 시장금리 음영은 근사치입니다(6개월 변화로 찾은 뒤 국소 저점·고점에 맞추고, 3개월 미만 구간은 제외).
- 상관 표의 빈 값은 '–'(0.00이 아님). 배지는 CI가 0을 포함하면 '유의하지 않음', 제외하면 '다중비교 미보정, 참고용'.
- 비중첩 연간 상관은 12개 시작월의 최소~최대·중앙값. 52주 변화율 비교 기간은 2013-05~로 통일.


## 표본이 부족한 상관 행 표시 (2026-11-29, 4차 검토)

- n이 24 미만이거나 블록 부트스트랩 CI를 계산할 수 없는 행(예: 2021-07~2022-12, n=18)은 숫자를 흐리게 하고, 'n=18, 유효표본 약 4, 판단하기엔 부족'처럼 명목 n과 자기상관 조정 n_eff를 밝힙니다. n_eff는 n≥24가 아니어도 AR(1)로 대략 계산합니다.

## 박스 교체 후 소스 복구 (2026-12-01)

- 2026-12-01 박스 교체 뒤 소스 전체가 복원됐고, 게시본(f9a255b9)과 대조함: `data/`·`src/`로 다시 만든 HTML의 내장 가격·금리 자료, CSS, 본문, JS가 게시본과 같음(글꼴 부분집합 바이트만 다르고 글리프 528개 동일).
- 이번에 바뀐 점: 대표단지 링크·`.xlink` CSS를 `src/`에 반영(4374b096에서 publish/index.html에만 있던 것). `update.py`를 원자적 교체·되돌림, 같은 기준 병합·재기준 감지, 금리 `MINOR` 구분, 생성 HTML 브라우저 검사, `publish/data/status.json`에 `status` 기록으로 다시 씀. 글꼴 부분집합을 결정적으로 만듦(같은 입력 → 같은 HTML), 원본 글꼴이 없으면 자동 다운로드(md5 확인). 시험은 시스템 Chrome으로도 돌게 함.
- 이 소스는 저장소 `dashboard-src/`에 백업. 원자료(raw/)·글꼴 원본은 올리지 않음(README의 복구 절차 참고).
