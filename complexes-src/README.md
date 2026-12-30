# 대표단지 실거래·호가 페이지 (complexes/)

단독 페이지 `complexes.html` (데이터·글꼴 내장, 오프라인 동작). 사이트 루트에 `complexes.html`로 두면 상단 "← 지역별 가격지수 대시보드"가 `./`로 연결.

- `complexes_config.json` 단지 목록(이름·권역·시군구코드·법정동·국토부 단지명 후보·전용면적 범위·네이버 URL). 재생성: `tools_make_config.py`
- `naver_targets.json` **네이버 일일 호가(84 중심·59㎡대)의 단일 기준**: 54개 단지(현재 하루 90건 = 84 53건 + 59 37건, 45/45로 나눔, 묶음마다 9건; 호가 제외 목동14 84·시범현대 59·시범우성 59는 뺌. 2026-12-30 잠실장미1차 71.2㎡·신반포2차 68.91㎡·목동신시가지 5단지 65.08㎡·트리마제 69.72㎡를 59 자리에 추가, required_from_59 2026-12-31. 2026-12-14에 메이플 자이·아시아선수촌·잠실장미1차·여의도 대교·여의도 삼익 5곳 추가: 메이플 자이는 84+59, 나머지 4곳은 84 대체 평형, required_from 2026-12-14라 첫 읽기는 12-14 10~13시 수집 → 그 전에는 화면에 "수집 예정", 필터 URL 확인 기록 data/work_add_1213/) naver_id·이름·필터된 fin.land 목록 URL·평형 타입·참고 읽기(extra_reads)·읽는 법(recipe)·하루치 JSON 형식. `tools_make_naver_targets.py`는 2026-12-03 시드 생성용이라 다시 돌리면 이후 단지·recipe를 덮어씁니다. 추가는 `naver_targets.json`을 직접 고칩니다.
- `data/naver_asks_daily.csv` 네이버 일일 최저 호가(추가 전용, 하루 단지당 1행) · `data/naver_asks_daily_extra.csv` 참고용 다른 평형(본 시리즈와 섞지 않음) · `data/naver_daily/YYYY-MM-DD.json` 하루치 원본
- `ingest_naver.py` 하루치 JSON 검증 → CSV 추가 → 빌드 → `data/naver_push_manifest.json` (59㎡ 호가는 `--daily59`, 아래 '매일: 59㎡대 호가')
- `make_daily_work.py`(2026-12-10 추가): 매일 읽기 작업 폴더 `data/work_MMDD/`를 `naver_targets.json`에서 만듦 — 항상 10묶음 `in_1..in_10`. 10:00 읽기 in_1..in_5 = 앞쪽 ceil(n/2)건, 11:00/13:00 읽기 in_6..in_10 = 나머지, 각 절반 안에서 고르게 나눔(64건 → 32/32, 82건 → 41/41, 90건 → 45/45). 91건 이상이면 멈춤(한 번에 45건 한도). 폴더에 `jobs_check.json`(지문: 단지 수·읽기 수·비-pending 작업 해시, 누락·중복·orphan 검사, pass)도 씀. `--check`는 저장된 지문이 현재 `naver_targets.json`과 같으면 0, 아니면 3. `--force`는 in_*만 다시 쓰고 out_*은 그대로 두며, 다시 쓴 뒤 out에 같은 단지·크기 읽기가 두 번 이상이면 duplicates, 목록에 없는 읽기는 orphans로 표시. merge는 duplicates가 있으면 거부. 네이버 URL이 없는(pending) 대상은 뺌. 같은 폴더에 `merge_MMDD.py`(out_*.json 합치기, pending 제외 대상이 모두 있을 때만 씀)도 만듦. 사용: `python3 make_daily_work.py 2026-12-11 [--dry-run] [--force]`. 검사: `tests/test_daily_work.py`
- `apply_naver_targets.py` 도우미가 찾은 네이버 id·필터 URL(84 `filtered_url`, 59 `filtered_url_59`)을 `naver_targets.json`에 검증하며 합침(`tools_make_naver_targets.py` 대신 사용)
- 화면 추가(2026-12-11): 정비사업(재건축·리모델링) 진행 단지 배지. 표시 대상·단계·근거는 `redev_status.json`(단지 id별 type·stage·asof·basis)에서만 읽고 빌드가 데이터에 `redev`로 붙입니다(설정 파일·수집과 무관). 단계는 바뀌므로 갱신할 때 이 파일을 고치세요. 상단 '실거래 목록'과 차트 카드는 데스크톱(1101px 이상)에서 같은 높이(목록은 카드 안에서 스크롤), '자료 관리·출처·주의사항'은 '호가 기록'과 같은 들여쓰기. 검사: `tests/ui_redev_layout_test.py`
- 화면 추가(2026-12-14, 사용자 요청 t97u): **근저당 설정 가능 매물**을 실거주 최저 호가와 별도로 기록·표시. 하루치 JSON(읽기마다·`extras`도)에 선택 칸 `seller_mortgage` = `{"price_manwon": 만원 정수|null, "loan_limit": "6억"·"최대 10억"·"금액 미기재(협의)", "note": 원문 근거}`. 일일 CSV 3종(84·59·참고)의 맨 끝 열 `seller_mortgage`(JSON 문자열, 빈 칸 = 없음)에 들어가고, 예전 CSV에 열이 없어도 그대로 읽습니다(다음 추가 때 빈 열이 붙음). 빌드는 행에 `mg`({p, lim, note})로 붙이며(없으면 키 없음) 최저가·제외·전일 대비 계산은 건드리지 않습니다. 수집 규칙은 `read_instructions_template.md` 11번(가격은 글에 적힌 경우만, 금액을 지어내지 않음). 화면: 단지 상세 카드 위 초록 줄(`#mgrow`), 요약 표·모바일 카드의 보조 줄 `근저당 44.2억(한도 협의)`, 호가 기록 표 해당 날짜 행, 참고 읽기 줄. 없으면 아무것도 안 보임. 2026-12-13 읽기 중 실제로 '근저당가능' 문구가 있던 6건(+참고 1건)은 `data/work_1213/mortgage_backfill_1213.py`로 반영(가격은 원문에 숫자가 있는 44.2억 1건만, 나머지는 가격 null). 검사: `tests/test_mortgage.py`·`tests/ui_mortgage_test.py`
- 화면 추가(2026-12-07): 호가−최근 실거래 갭에서, 최근 1건이 직전 3~5건 중위(같은 평형·해제 제외)와 10% 이상 다르면 ‘이상치 가능’을 표시하고 최근 3건(2건이면 2건) 중위 대비 갭을 함께 보여 줘요. 실거래 평당가도 같은 기준입니다.
- 화면 추가(2026-12-06): 단지 상세 아래 3줄(59 vs 84 평당가·호가−최근 실거래·최저가 매물 층)과 하단 '평형 비교' 표. 평당가는 전용면적÷3.3058 기준, 층은 저층=1~5층 또는 '저'·중·고층=6층 이상 또는 '중/고'(저장된 `lowest_floor` 사용). 해제 거래는 모든 계산에서 제외.
- `data/notes_log.csv` 특이사항 기록(추가 전용). ingest가 제외·이상 저가·전일 5% 이상 변동·기록 최저를 자동으로 남기고, 수동은 `python3 add_note.py --complex md_7 --size 59 --type url_fix --detail "..."` (`notes_log.py --backfill YYYY-MM-DD`로 그날 자동 행을 다시 씀).
- `data/naver_asks_daily59.csv` 59㎡대 일일 최저 호가(추가 전용, 열은 84 일일 CSV와 같음, 84 기록과 섞지 않음) · `data/naver_daily59/YYYY-MM-DD.json` 하루치 원본. 예전 이름 `data/naver_weekly59.csv`·`data/naver_weekly59/`는 새 파일이 없을 때만 읽고, `--weekly59`는 `--daily59`와 같음.
- `data/asking_prices.csv` 과거 호가(블로그 본문 명시값 47행 + 수동 기록). 화면에선 '블로그 인용(과거)' 점선으로 따로 표시
- `raw_molit/<시군구>_<YYYYMM>.json` 국토부 API 원자료
- `data/complexes_data.json`, `data/match_report.json`(매칭 점검), `data/complexes_status.json`
- `update_complexes.py`(fetch/build/update), `molit_fetch.py`, `src/template.html`
- `tests/`: `test_complexes.py` · `test_ingest_naver.py` · `ui_test.py`. `tests/fixture_complexes.html`은 가상 자료 — 게시 금지.

갱신(국내 네트워크 필요, 박스에선 data.go.kr TLS 차단):
```
python3 update_complexes.py --key-file .molit.key   # 빠진 달 + 최근 3개월 재수집 → 빌드 (키 파일은 맥에만, chmod 600, 저장소에 올리지 않음)
python3 update_complexes.py build                    # 호가 CSV만 바꿨을 때(raw_molit이 없으면 data/complexes_data.json의 실거래를 그대로 씀)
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
- 블로그 호가는 없음. 2026-12-03부터 네이버 일일 호가로 채움.
- 주간 갱신(`update_complexes.py`)은 설정의 시군구 목록을 쓰므로 11590도 자동 포함.

## 동작 단지(상도·흑석·사당)
- 상도(2026-12-02): 상도노빌리티(`e편한세상상도노빌리티`), 상도파크자이. 권역 '동작(상도)'.
- 흑석·사당(2026-12-05, 사용자 요청): 국토부 단지명 **흑석리버파크자이**(흑석동, 전용 84.94·84.96·84.99㎡), **래미안로이파크**(사당동, 전용 84.98㎡). 권역 '동작(흑석)'·'동작(사당)'. 네이버 목록은 같은 날 확인(흑석자이 id 131685, 로이파크 id 111467). `required_from: 2026-12-05`이라 그 전 날짜를 다시 넣을 때는 없어도 됩니다.

## 매일: 네이버 호가(2026-12-03~, 2026-12-05부터 실거주 제외)
1. `naver_targets.json`을 읽고, 단지마다 `filtered_url`(매매·해당 평형·낮은 가격순)을 브라우저로 엽니다. 비공개 API는 쓰지 않습니다. `naver_pending`인 단지는 먼저 단지 검색으로 `naver_id`·`filtered_url`·`types`를 채웁니다(`recipe`의 '단지 찾기').
2. 읽는 법은 `recipe`와 `daily_output`이 기준입니다. 요약: 상단 '매물 N', 실거주 가능 매물 가운데 최저가·동·타입·층, 그 가격의 카드 수(묶음은 1건), 다음 가격과 그 카드의 동·타입·층. 세안고·전세끼고·입주 불가·지분·경매·현금청산(매물)/입주권 없음 등 **적힌 조건**이 있으면 `excluded_listings`에 적고 최저·다음 가격에서는 빼요. 가격이 낮다는 이유만으로 빼지 않아요. 빼고 난 최저가가 다음 가격보다 대략 5% 이상 낮은데 사유가 없으면 제외하지 않고 `abnormal_low`로 표시합니다. `extra_reads`도 같은 규칙입니다.
3. 결과를 `data/naver_daily/YYYY-MM-DD.json`에 씁니다(형식은 `naver_targets.json`의 `daily_output`. 예: `example_read`, 과거 예시는 `data/naver_daily/2026-12-03.json`). 가격은 **만원 정수**(45억 = 450000)이고 `read_at`은 실제로 읽은 시각(`YYYY-MM-DD HH:MM KST`)입니다. 2026-12-05부터 `excluded_listings`(없으면 [])와 `abnormal_low`(없으면 false)는 필수입니다. 그 전 날짜에 이 칸이 없으면 제외 없음으로 읽습니다.
4. `TZ=Asia/Seoul python3 ingest_naver.py data/naver_daily/YYYY-MM-DD.json` 을 실행합니다. 같은 날짜를 다시 넣을 때는 `--replace`.
   - 필수 단지(`naver_pending`이 아니고, `required_from`이 있으면 그 날짜부터)가 모두 있는지, 같은 날짜가 이미 있는지, 만원 범위(3억~300억), 직전 값이나 최근 실거래와 3배 넘게 차이 나는지, 두 번째 가격 ≥ 최저가인지, 제외 사유가 있는지, 이상 저가면 다음 가격이 있는지, read_at이 미래가 아닌지를 검사합니다. 하나라도 걸리면 **아무것도 쓰지 않고** 종료 코드 2로 끝납니다. 머리글 매물 수(묶음 카드)보다 제외 건수(그룹 안 개별 매물)가 많으면 경고만 합니다.
   - 화면에서 다시 확인해 정말 맞는 큰 변동이면 `--accept-outlier <complex_id>`를 붙입니다. `--dry-run`은 검사만 합니다.
5. 통과하면 CSV에 추가하고 `complexes.html`을 다시 빌드한 뒤 `data/naver_push_manifest.json`을 씁니다. 그 파일에 있는 4개(`complexes.html`, `complexes-src/data/naver_asks_daily.csv`, `…_extra.csv`, `complexes-src/data/naver_daily/<date>.json`)를 커밋 한 번(`$file` 4개)으로 올리고 Pages 실행을 확인합니다. 제외 목록은 별도 파일이 아니라 일일 CSV 칸(`excluded_listings`, `abnormal_low`)에 들어갑니다.
- 박스가 초기화됐다면 `complexes-src/`를 복구하고 글꼴만 받으면 됩니다(raw_molit 없이 저장소의 `data/complexes_data.json` 실거래를 씀).
- 규칙 적용 전날과 첫날을 비교할 때, 제외 매물이 오늘 최저가보다 싸서 최저를 바꾼 경우에만 전일 대비를 '기준 변경'으로 표시합니다. 제외가 없거나 오늘 최저보다 낮지 않으면 실제 등락입니다. 이상 저가가 있으면 다음 호가의 전일 대비도 함께 봅니다.

## 매주: 국토부 실거래(금요일 07:00 KST)
1. 맥 `~/.grokbox/seoul-dashboard/complexes`에서 `python3 update_complexes.py fetch --key-file .molit.key --workers 1` 을 실행합니다(빠진 달과 최근 3개월을 다시 받음). 키는 출력하지 않고 박스·저장소에 복사하지 않습니다.
2. 맥에서 `tar czf ~/.grokbox/seoul-dashboard/raw_molit.tgz -C ~/.grokbox/seoul-dashboard/complexes raw_molit` 을 실행합니다(키 제외).
3. 그 파일을 CopyToBox로 박스에 옮기고 `complexes/`에 풉니다.
4. 박스에서 `TZ=Asia/Seoul python3 update_complexes.py build` 를 실행합니다. 실거래가 절반 넘게 줄면 빌드를 거부하고 기존 결과를 유지합니다.
5. 테스트 3종을 돌립니다.
6. `complexes.html`, `complexes-src/data/complexes_data.json`, `match_report.json`, `complexes_status.json`을 올립니다.

## 59㎡대 보기(2026-12-05~, 사용자 요청): 84 중심, 59 호가는 매일
- 화면: 요약 위의 `대표 평형 (84 중심)` / `59㎡대 N개` 전환 버튼. 기본은 84. `?view=59` 로 바로 59 보기. 59 보기에서는 59㎡대 거래가 있는 단지만 보이고 없는 단지는 '59 없음'으로 이름만 안내합니다. 호가 열은 84와 같이 '전일 대비'(첫날은 '–'·2일째부터).
- 59 밴드: 같은 단지명·법정동에서 전용 **55~62㎡**(`area59`, 84 밴드와 겹치지 않음). 정확한 전용은 단지 카드·`s59.sizes`에 표시. 해제·중복 신고·월 중위·표본 규칙은 84와 같고, 데이터는 `complexes_data.json`의 단지별 `s59`(없으면 null)에 있습니다. 84 값과 `latest_contract`는 59 때문에 바뀌지 않습니다(`latest_contract59`는 따로).
- 갱신 주기: **84 호가 매일 · 59 호가 매일 · 실거래(84·59 모두)는 국토부 자료를 매주(금요일 루틴) 빌드에 반영**.
- 59 호가 읽기: `naver_targets.json`의 `recipe_59`가 기준(84와 같은 실거주 제외·이상 저가 규칙, 평형만 59㎡대). `has59`인 단지만, `filtered_url_59`(없으면 `naver_pending_59`) 목록을 열어 `data/naver_daily59/YYYY-MM-DD.json`(형식은 일일과 같고 extras 없음)에 씁니다. 59 타입이 네이버에 없거나 0건이면 `header_count=0`·가격 null. 첫 기록은 2026-12-05.
- 반영: `TZ=Asia/Seoul python3 ingest_naver.py --daily59 data/naver_daily59/YYYY-MM-DD.json [--replace] [--dry-run]` → `data/naver_asks_daily59.csv`에 추가 → 빌드 → `data/naver_daily59_push_manifest.json`(3파일). `--weekly59`와 `data/naver_weekly59/`는 예전 이름이며 같은 동작을 합니다.
- 매일 게시(84+59+특이사항, 7파일, `push_files` 2회·한 번에 `$file` 최대 4개):
  1회차(4): `complexes.html`, `complexes-src/data/naver_asks_daily.csv`, `complexes-src/data/naver_asks_daily_extra.csv`, `complexes-src/data/naver_daily/<date>.json`
  2회차(3): `complexes-src/data/naver_asks_daily59.csv`, `complexes-src/data/naver_daily59/<date>.json`, `complexes-src/data/notes_log.csv`
- 특이사항: 호가를 넣을 때 `data/notes_log.csv`에 자동 행이 쌓입니다(열: date, time_kst, complex_id, complex_name, size(84/59/all), type(excluded|abnormal_low|chg_5pct|new_low|url_fix|read_fail|data_note), detail, source(auto|manual), event_key). `--replace`는 그 날짜·평형의 자동 행만 다시 쓰고 수동 행은 남깁니다. 수동 추가: `python3 add_note.py --complex <id> --size 84|59|all --type <type> --detail "..."`.
- 이 저장소의 `complexes-src/data/`(호가 CSV·하루치 JSON·notes_log)는 GitHub에 올라가지만, 박스 초기화에 대비해 Google Drive 등에도 주기적으로 복사해 두는 것이 좋습니다.
- 새 단지·새 URL 반영: 도우미가 찾은 값은 `data/naver_new_targets_YYYY-MM-DDb.json`(배열: `complex_id, naver_id, naver_name, filtered_url, types, filtered_url_59, types_59`)에 쓰고 `python3 apply_naver_targets.py <파일> [--dry-run]`. 잘못된 주소(fin.land 아님·`tradeTypes=A1` 없음)·59 대상 아닌 단지는 거부하고 파일을 건드리지 않습니다.
- 한가람·강촌의 84 읽기 `required_from`은 2026-12-06부터입니다(12-05 기록은 이미 들어가 있음).
