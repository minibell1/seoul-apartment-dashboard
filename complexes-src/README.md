# 대표단지 실거래·호가 페이지 (complexes/)

단독 페이지 `complexes.html` (데이터·글꼴 내장, 오프라인 동작). 사이트 루트에 `complexes.html`로 두면 상단 "← 지역별 가격지수 대시보드"가 `./`로 연결.

- `complexes_config.json` 단지 목록(이름·권역·시군구코드·법정동·국토부 단지명 후보·전용면적 범위·네이버 URL). 재생성: `tools_make_config.py`
- `data/asking_prices.csv` 호가 기록(블로그 본문 명시값 47행 + 이후 사람이 확인한 값)
- `raw_molit/<시군구>_<YYYYMM>.json` 국토부 API 원자료
- `data/complexes_data.json`, `data/match_report.json`(매칭 점검), `data/complexes_status.json`
- `update_complexes.py`(fetch/build/update), `molit_fetch.py`, `src/template.html`
- `tests/` 로직 13 + 화면 34. `tests/fixture_complexes.html`은 가상 자료 — 게시 금지.

갱신(국내 네트워크 필요, 박스에선 data.go.kr TLS 차단):
```
python3 update_complexes.py --key-file .molit.key   # 빠진 달 + 최근 3개월 재수집 → 빌드 (키 파일은 맥에만, chmod 600, 저장소에 올리지 않음)
python3 update_complexes.py build                    # 호가 CSV만 바꿨을 때
```
글꼴 원본: ../fonts/PretendardVariable.woff2 (없으면 src/font-subset.woff2 캐시 사용)

## 저장소 백업(complexes-src/)과 복구
저장소의 `complexes-src/`에는 키·가상자료(fixture)·원자료(raw_molit, 약 78MB)를 뺀 소스만 들어 있습니다. 박스가 초기화되면:
1. `complexes-src/`를 받아 `seoul-dashboard/complexes/`로 둡니다.
2. 글꼴: `mkdir -p ../fonts && curl -L -o ../fonts/PretendardVariable.woff2 https://github.com/orioncactus/pretendard/raw/main/packages/pretendard/dist/web/variable/woff2/PretendardVariable.woff2`
3. 맥(국내 망)에서 `python3 update_complexes.py fetch --key-file .molit.key` → 12개 시군구 × 2020-01~ 전체 약 3분(호출 약 1,000회, 일 한도 10,000). 429가 나면 `--workers 1`로 다시 실행하면 빠진 달만 받습니다.
4. `python3 update_complexes.py build` → `complexes.html`을 저장소 루트에 올립니다.

## 매칭 메모(2026-12-01, 국토부 자료로 확인)
- 국토부 단지명에 괄호로 동 표기가 붙음(예: `현대14차(203,204,205,206동)`, `선경1차(1동-7동)`) → 비교 전 괄호 내용 제거.
- 압구정 현대 10·13·14차 전용 84㎡는 현대14차에만 있음(10차 108㎡, 13차 105~108㎡).
- 신현대 = `신현대9차/11차/12차`, 35평형 전용 107~112㎡. 잠실주공5단지 = `주공아파트 5단지`. 한강맨션 = `한강맨숀`(31평 → 101.95·102.22㎡). 마포래미안푸르지오 = 1~4단지 합산. 과천 푸르지오써밋 = `센트럴파크푸르지오써밋`.
- 목동7단지 32평(전용 89.05㎡)은 2020년 이후 거래 2건뿐.
- 블로그에 적힌 실거래 15건 모두 자료와 일치(계약일·층·금액).
- 신반포2차 35평 = 115타입 전용 107.31㎡(공급 116.1㎡). 30평 92.2㎡·31평 93.71㎡는 제외(2026-12-01 수정). 블로그 호가 44억은 30평 시세에 더 가까워 확인 필요.

## 계산 규칙(2026-12-01 리뷰 반영)
- 중복 신고: 해제되지 않은 거래 중 계약일·금액·층·전용면적·단지명·동이 모두 같으면 1건만 남김. 원인은 국토부 API가 같은 달 응답 안에 같은 행을 여러 번 돌려주는 것(월 파일 간 겹침·최근 3개월 재수집 때문 아님, 각 파일 행 수 = totalCount). 단지별 제외 건수는 `match_report.json`의 `dup_removed`, 페이지 각주.
- 최근 3개월 중위: 신고기한 30일이 끝난 마지막 월(`meta.complete_through`, 수집일 기준)과 마지막 거래월 중 이른 달까지 3개월.
- 표본 적음: 해당 구간 거래가 5건 미만이면 배지와 흐림(0건은 '자료 없음').
- 여러 단지 합산(마래푸 1~4단지 등): `parts`에 단지별 2024년 이후 건수·중위.

## 상도 2단지 추가(2026-12-02, 사용자 요청)
- 동작구(11590) 상도동: `e편한세상상도노빌리티`(상도노빌리티), `상도파크자이`. 전용 84㎡ 타입(84.87~84.97㎡)만, 권역 '동작(상도)'.
- 블로그 호가가 없어 호가 칸은 '수집 예정'. 값은 지어내지 않음 — 호가는 `data/asking_prices.csv`에 사람이 확인한 값으로 추가.
- 주간 갱신(`update_complexes.py`)은 설정의 시군구 목록을 쓰므로 11590도 자동 포함.
