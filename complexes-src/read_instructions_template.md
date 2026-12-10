# Daily Naver 호가 read — 2026-12-10 (84 + 59, 실거주 rule)

Jobs: /workspace/seoul-dashboard/complexes/data/work_1210/in_1.json ... in_8.json (8 batches, 64 reads = 40 size-84 + 24 size-59; bp_sbp2 and md_7 also have extra_reads).
Each job: complex_id, name, naver_name (name shown on Naver), size (84 or 59), url (open exactly this), types (expected 평형 types), optional extra_reads (list with key + filtered_url + types).
Results: append each completed read to /workspace/seoul-dashboard/complexes/data/work_1210/out_<batch>.json (a JSON array; create [] if missing). Save after EVERY read.

## Hard rules
- Normal page browsing only. NO sign-in, NO developer tools, NO Naver API / internal endpoints.
- Close popups / stray ad tabs.
- Captcha or block page: STOP. Record which job you were on and report. Do not force it.
- Never invent values and never copy yesterday's values. If a page cannot be read, leave it unwritten and report it.
- If the url does not open the listing list with the right filters (known quirk: some URLs without center= show only the map; adding "&center=3zhF48-2AM354" fixes it), fix it that way or re-set by hand: 매매 only, the listed types, 낮은가격순. Say so in notes.
- read_at = the real KST time you read the cards, "YYYY-MM-DD HH:MM KST" (today 2026-12-10). Get it from the box clock, e.g. TZ=Asia/Seoul date '+%F %H:%M KST'.

## Reading one list
1. Open the job url. Confirm: named complex (naver_name), 매매 only, expected types, 낮은가격순. Header "매물 N" -> header_count (before exclusions).
2. Naver lists 확인매물 cards first (sorted by price), then unverified 등록 cards (sorted again from the lowest). Scroll far enough to see where the 등록 cards begin and merge both runs when finding the lowest / next price. A grouped card "N곳" = ONE card; a 확인매물 card and a 등록 card for the same unit = ONE.
3. 실거주 exclusion: skip a card (and list it in excluded_listings with price, dong, type, floor, reason) when its card text/tags/description show it is NOT move-in-able or is priced down by a condition:
   - 세안고, 전세안고, 전세끼고, 세끼고, 월세안고, 임대안고, 전세포함, 임대차 승계 / 세입자 승계 required, 갭투자 (incl. '갭투 추천'), 투자용
   - 입주 불가 or 입주 협의 because a tenant stays; 입주가능일 more than ~6 months away
   - 지분 sale, 경매, 토지거래허가 미승인, 대지권 미등기, 일부 매도
   - 현금청산(매물) / 입주권 없음 (cash-out sale, no 입주권: the buyer cannot move in). Reason text e.g. '현금청산매물, 입주권 없음' (2026-12-10 rule)
   NOT conditions: a plain "입주협의" alone; 재건축 조합원 승계; 대지지분 info; 이주비 대출 승계; 근저당 가능; "급매".
   Exclude only on a stated condition, never just because the price is low. Unclear -> keep it and write "조건 불명확" in notes.
   If a group card may contain cheaper members, open/expand the group to check.
4. If the lowest card(s) are ~5% or more under the next price without a stated reason, open that listing's detail page by normal browsing and check description + 입주가능일. Stated condition -> exclude; none -> keep, and mark abnormal_low.
5. lowest_ask_manwon = lowest eligible price (low end of a range), 만원 integer: 45억=450000, 45억 5,000=455000, 39억9,900=399900.
   Same card: lowest_dong (e.g. "205" or "205동", as shown), lowest_type = full type text incl. 전용 as on the card (e.g. "110.84A㎡ (전용84.95A)"), lowest_floor as shown ("저/14층", "7/15층", "중/33층").
6. count_at_lowest = number of eligible cards at exactly that price (group = 1).
7. second_* = next distinct eligible price and its card's dong/type/floor. null if none.
8. abnormal_low: after exclusions, if lowest eligible is ~5%+ under next distinct eligible price with no stated condition: {"flag":true,"price_manwon":...,"dong":...,"type":...,"floor":...,"note":"다음 호가(X억)보다 약 N% 낮으나 사유 미기재. 상세 확인: ..."}; else false.
9. header_count 0 -> prices/dong/type/floor/count null, excluded_listings [], abnormal_low false.
10. extra_reads: open that extra filtered_url too, same rules, put result under extras.<key> (no complex_id, no size inside).

## Output object per read (append to out_<batch>.json array)
{
 "complex_id": "...", "size": 84,
 "header_count": 0,
 "lowest_ask_manwon": 0, "lowest_dong": "...", "lowest_type": "...", "lowest_floor": "...",
 "count_at_lowest": 0,
 "second_price_manwon": 0, "second_dong": "...", "second_type": "...", "second_floor": "...",
 "excluded_listings": [{"price_manwon":0,"dong":"...","type":"...","floor":"...","reason":"..."}],
 "abnormal_low": false,
 "notes": "short factual notes: filter status, what cards were at lowest/next, exclusions seen",
 "read_at": "2026-12-10 HH:MM KST",
 "extras": {"<key>": { ...same fields without complex_id/size... }}
}

When your batch is done, reply with a compact table: complex_id, size, header_count, lowest (dong/type/floor), count_at_lowest, second, excluded (count), abnormal_low, read_at, issues (URL fixes, unreadable, blocks).
