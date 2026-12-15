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
11. 근저당 설정 가능 매물 = 집주인(매도인) 대출 형태만 (seller_mortgage, 2026-12-15 rule, 종민님 기준 "전세 안고는 안돼. 집주인대출 형태여야만 해") — record it SEPARATELY; it never changes lowest/second/exclusions.
   - Record ONLY cards where the text clearly shows the OWNER/SELLER lends the buyer part of the 잔금 and sets a 근저당 for the buyer. Examples: "주인근저당가능", "집주인 근저당", "매도인 근저당(대출) 가능", "매도자대출/매도인대출", "근저당설정가능", "근저당 N억 가능", "잔금근저당협의", "근저당 많이 안아줌" (market phrase meaning the seller lets the buyer use a 근저당). A card/group that only says "근저당가능" is also OK when the same card text has NO 전세·세안고·승계 mention.
   - DO NOT record when:
     * the same card text mentions 세안고, 전세안고, 전세끼고, 월세/임대 안고, 임대차 승계 — including choice forms like "입주 또는 세안고". Examples to skip: 은마 "전세안고가능한 매매도있음,근저당10억가능"; 과천 래미안슈르 59 "입주 또는 세안고 주인근저당가능"; 원베일리·반포자이 "근저당가능한 매매도있음,세안고가능한 매매도있음".
     * it is an assumption of an EXISTING loan: "근저당 승계", "대출 승계", "근저당 안고 매수".
     * it is unclear -> do not record.
   - If the card you first looked at fails but another card of the same complex/size passes, record that other card instead. Use only prices written in the text; loan_limit exactly as written, or "금액 미기재(협의)" if no amount.
   - Keep the 실거주 lowest/second/count/excluded_listings/abnormal_low logic exactly as above (근저당 가능 is still NOT an exclusion condition). Only cards that are otherwise 실거주-eligible count; a card already excluded (e.g. "세안고 (근저당 가능)") is NOT a seller_mortgage record.
   - Scan the same cards you scanned for the lowest/next price (at least everything up to the next distinct price; also the first ~30 cards if you scrolled that far). Do not open extra detail pages just for this.
   - Fields: seller_mortgage = {"price_manwon": int|null, "loan_limit": "...", "note": "..."}; omit the key (or null) when nothing qualifies.
     * price_manwon = the 매매 호가 (만원 integer) of the recorded listing, ONLY if the text/card states it: the card's own price when the card itself is tagged, or the number written in the text ("근저당 가능한 매매44.2억" -> 442000). If the text only says "근저당가능한 매매도있음" with no price, use null (do NOT assume it is the card's price). If several listings qualify, use the lowest stated price and mention the others in note.
     * loan_limit = the 근저당 amount exactly as written ("6억", "최대 10억", "10억/20억"); if the listing gives no amount write "금액 미기재(협의)". Never invent or infer an amount.
     * note = short quote of the recorded card's description (the evidence) + which card (동/타입/층/가격), max ~150 chars. Quote only the recorded card; do not copy 세안고/전세 phrases from other cards into note (ingest drops a seller_mortgage whose note mentions 세안고/전세/월세·임대 안고/임대차 승계/근저당·대출 승계).
   - Works the same for size 84, size 59 and extras.<key> reads. A read with header_count 0 has no seller_mortgage.

## Output object per read (append to out_<batch>.json array)
{
 "complex_id": "...", "size": 84,
 "header_count": 0,
 "lowest_ask_manwon": 0, "lowest_dong": "...", "lowest_type": "...", "lowest_floor": "...",
 "count_at_lowest": 0,
 "second_price_manwon": 0, "second_dong": "...", "second_type": "...", "second_floor": "...",
 "excluded_listings": [{"price_manwon":0,"dong":"...","type":"...","floor":"...","reason":"..."}],
 "abnormal_low": false,
 "seller_mortgage": {"price_manwon": 442000, "loan_limit": "금액 미기재(협의)", "note": "104동 고/12층 카드: '근저당가능한 매매44.2억도있음'"},   // optional (rule 11); null/omitted when none. price_manwon may be null; loan_limit is "6억"/"최대 10억" only if written
 "notes": "short factual notes: filter status, what cards were at lowest/next, exclusions seen",
 "read_at": "2026-12-10 HH:MM KST",
 "extras": {"<key>": { ...same fields without complex_id/size... }}
}

When your batch is done, reply with a compact table: complex_id, size, header_count, lowest (dong/type/floor), count_at_lowest, second, excluded (count), abnormal_low, read_at, issues (URL fixes, unreadable, blocks).
