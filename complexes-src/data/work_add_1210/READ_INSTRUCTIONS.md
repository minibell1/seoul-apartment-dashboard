# 신규 대표단지 6곳 — 네이버 단지 찾기 + 오늘(2026-12-10) 첫 호가 읽기

Jobs: data/work_add_1210/discovery_jobs.json (6 complexes: js_parkrio, bd_sb_hanyang, bd_sb_hanshin, bd_sb_woosung, bd_sb_hyundai, ys_centerforet).
Output: data/work_add_1210/out_discovery.json — a JSON array, one object per complex. Create `[]` if missing. **Save after EVERY complex** (append, write the file immediately).
Do not edit naver_targets.json, do not ingest, do not publish. That is done separately with apply_naver_targets.py and ingest_naver.py.

## Hard rules
- Normal page browsing only on fin.land.naver.com (new.land.naver.com closes 2026-12-23, do not use it). NO sign-in, NO developer tools, NO Naver API / internal endpoints, NO hand-built URLs.
- Captcha or block page: STOP, record which job you were on, report. Never invent values; never copy values from other complexes or other days. If something cannot be read, leave it empty and say why in notes.
- Same 실거주 / 이상 저가 reading rules as the daily jobs: read_instructions_template.md (same rules as the daily jobs; also data/work_1210/READ_INSTRUCTIONS.md) sections "Reading one list" and the output fields (header_count, lowest_*, count_at_lowest, second_*, excluded_listings, abnormal_low, read_at, notes). Follow them exactly.

- Also exclude 현금청산(매물) / 입주권 없음 listings (the buyer cannot move in); list them in excluded_listings with the reason (2026-12-10 rule).

## Per complex
1. On fin.land.naver.com search the complex with search_terms (try the next term if no hit). Pick the complex whose name, 법정동/번지 (molit_address) and built year match. Several similar names exist in 분당 서현동 시범단지 — check the address, not just the name. If you cannot tell which one is right, or Naver splits it into more than one complex, STOP and report the candidates (name, address, 준공, 세대수) instead of choosing.
2. naver_id = the complexId in the complex page address (digits only). naver_name = the name shown on Naver.
3. **84 list**: set 매매 only, check every 평형 type whose 전용 matches `sizes.84.molit_area_m2`, set 낮은가격순. Confirm header "매물 N" and that the cards match. Copy the full address-bar URL (https://fin.land.naver.com/map?...layer=...&tradeTypes=A1...) as filtered_url, and list the checked types exactly as shown (e.g. "111.06A㎡ (전용87.05A)") in types.
4. **59 list**: same for `sizes.59` → filtered_url_59 and types_59. A separate URL per size (do not mix 84 and 59 types in one list).
5. URL quirk: some URLs without center= show only the map. If the copied URL opens the map but not the card list when pasted into a fresh tab, add "&center=3zhF48-2AM354" and re-check; say so in notes. Do not alter the layer= token by hand.
6. First read for today: read each list per the daily rules and fill first_read_84 / first_read_59 with the same fields as a daily read (complex_id not needed inside): header_count, lowest_ask_manwon, lowest_dong, lowest_type, lowest_floor, count_at_lowest, second_price_manwon, second_dong, second_type, second_floor, excluded_listings ([] if none), abnormal_low (false or object), read_at ("2026-12-10 HH:MM KST", real time from the box clock: TZ=Asia/Seoul date '+%F %H:%M KST'), notes.
   If a size has no listings: header_count 0, prices/dong/floor/count null, excluded_listings [], abnormal_low false.

## Output object (one per complex)
{
 "complex_id": "js_parkrio",
 "naver_id": "digits",
 "naver_name": "name shown on Naver",
 "naver_address": "address shown on Naver", "naver_households": int|null, "naver_built": "YYYY"|null,
 "filtered_url": "https://fin.land.naver.com/map?...",
 "types": ["…㎡ (전용84.79)", ...],
 "filtered_url_59": "https://fin.land.naver.com/map?...",
 "types_59": ["…㎡ (전용59.64)", ...],
 "first_read_84": { ...daily read fields... },
 "first_read_59": { ...daily read fields... },
 "notes": "issues, URL fixes, area/dong mismatches, anything unclear"
}
filtered_url/types and filtered_url_59/types_59 are exactly what apply_naver_targets.py reads (omit a pair if that size is not on Naver).

## When done
Reply with a compact table: complex_id, naver_id, naver_name, 84 types, 59 types, header_count 84/59, lowest 84/59 (만원), read_at, issues.
