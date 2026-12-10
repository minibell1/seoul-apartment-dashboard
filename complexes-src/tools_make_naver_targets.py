"""1회용: data/naver_setup_batch{1,2,3}.json(2026-12-03 fin.land 초기 설정) → naver_targets.json + data/naver_daily/2026-12-03.json(시드).
2026-12-05 이후 단지(흑석리버파크자이·래미안로이파크)와 recipe/스키마는 naver_targets.json이 기준이다. 이 스크립트를 다시 돌리면 시드와 pending 단지를 덮어쓰니 함부로 실행하지 말 것.
read_at이 배치 파일 저장 시각보다 늦게 적힌 행은 저장 시각을 상한으로 쓰고 원기록을 notes에 남긴다."""
import json, os, datetime
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
cfg = {c["id"]: c for c in json.load(open(os.path.join(HERE, "complexes_config.json"), encoding="utf-8"))["complexes"]}
FIELDS = ["header_count", "lowest_ask_manwon", "lowest_dong", "lowest_type", "lowest_floor", "count_at_lowest", "second_price_manwon"]
EXTRA_LABEL = {
    "extra_92": ("30평 전용 92.2㎡(참고)", "블로그의 '35평'은 전용 107.31㎡로 매칭. 30평(92.2㎡)은 참고로만 따로 읽음"),
    "extra_supply_88_91": ("공급 약 90㎡ 타입 · 전용 66.6~74.12㎡(참고)", "기본 시리즈는 국토부와 같은 전용 88~91㎡(32평, 89.05㎡). 공급 기준 88~91㎡ 타입은 참고로만 따로 읽음"),
}
RECIPE = [
    "1. filtered_url을 그대로 연다(fin.land.naver.com, 매매 A1 · 해당 평형 체크 · 낮은 가격순 PRICE_ASC가 layer= 토큰에 들어 있음). 필터를 손으로 바꾸지 않는다. naver_id·filtered_url이 비어 있는 단지(naver_pending)는 아래 '단지 찾기'를 먼저 한다.",
    "2. 목록 머리의 '매물 N'을 header_count로 적는다(필터 적용 후 숫자). 이 숫자는 제외 전 전체 매물 수다.",
    "3. 실거주 제외 규칙. 카드 문구·태그·상세 설명에 입주가 안 되거나 조건 때문에 가격이 내려간 매물이면 그 카드는 최저·두 번째 가격을 고를 때 건너뛰고, excluded_listings에 가격·동·타입·층·사유를 적는다. 예: 세안고, 전세안고, 전세끼고, 월세안고, 임대차 승계나 세입자 승계 필수, 갭투자, 투자용; 세입자가 있어 입주 불가·입주 협의, 또는 입주가능일이 대략 6개월보다 먼 경우; 지분, 경매, 토지거래허가 미승인, 대지권 미등기, 일부 매도, 현금청산(매물)·입주권 없음(2026-12-10 추가: 사는 사람이 입주할 수 없음) 등 분명한 조건. 적힌 조건이 있을 때만 제외하고, 가격이 낮다는 이유만으로 빼지 않는다. 조건이 불분명하면 제외하지 않고 notes에 '조건 불명확'을 남긴다.",
    "4. 최저 카드가 바로 다음 가격보다 대략 5% 이상 싼데 카드에 사유가 없으면, 일반 브라우저로 그 매물 상세를 열어 설명과 입주가능일을 확인한다(비공개 API 금지). 상세에 위 조건이 있으면 제외하고, 없으면 제외하지 않는다.",
    "5. 제외하고 남은 실거주 가능 매물 가운데, 첫 카드의 가격 범위 중 낮은 쪽을 lowest_ask_manwon(만원 정수, 45억=450000, 45억5,000=455000)으로 적는다. 그 카드의 동·타입·층을 lowest_dong / lowest_type / lowest_floor로 적는다.",
    "6. 그 최저가로 시작하는 실거주 가능 카드 수를 count_at_lowest로 센다. 여러 중개사가 함께 올린 묶음(그룹) 카드는 1건으로 센다.",
    "7. 실거주 가능 매물 중 최저가와 다른 첫 가격(다음으로 낮은 서로 다른 가격)을 second_price_manwon(곧 next_price_manwon)으로 적고, 그 카드의 동·타입·층을 second_dong / second_type / second_floor로 적는다. 없으면 null. next_price_manwon·next_dong·next_type·next_floor를 써도 되며 값은 second_*와 같아야 한다.",
    "8. excluded_listings는 {price_manwon, dong, type, floor, reason}의 목록이다. 없으면 빈 목록 []을 반드시 넣는다(칸을 생략하면 '규칙 적용 전'으로 읽힘). 2026-12-05부터는 이 칸이 필수다.",
    "9. 제외 뒤에도 실거주 가능 최저가가 다음 실거주 가능 가격보다 대략 5% 이상 낮은데 카드·상세에 조건이 없으면, 그 매물은 제외하지 말고 abnormal_low에 flag=true와 가격·동·타입·층·note를 적는다(예: '다음 호가보다 약 5% 이상 낮으나 사유 미기재'). 해당하지 않으면 abnormal_low는 false 또는 {flag:false}. 2026-12-05부터 필수.",
    "10. 매물이 0건이면 header_count=0, 가격·동·층·count는 null, excluded_listings=[], abnormal_low=false. 매물은 있는데 실거주 가능 매물이 0건이면 가격·동·층·count는 null이고 제외한 카드를 excluded_listings에 모두 적는다.",
    "11. extra_reads가 있는 단지는 그 URL도 같은 방법(제외 규칙·이상 저가 포함)으로 읽어 extras.<key>에 넣는다(본 시리즈와 섞지 않음).",
    "12. read_at은 실제로 화면을 읽은 시각(KST, 'YYYY-MM-DD HH:MM KST'). 추정·보정한 값을 넣지 않는다. 화면이 안 열리면 그 단지는 빼지 말고 notes에 사유를 적은 뒤 사람에게 알린다(설정에 있는 단지가 모두 있어야 반영됨).",
    "13. 비공개 API·내부 엔드포인트는 쓰지 않는다. 일반 브라우저 열람만.",
    "단지 찾기(naver_pending): fin.land.naver.com에서 단지명으로 검색해 동작구·해당 법정동·단지명이 맞는 단지를 연다. 주소의 complexes 번호 또는 단지 페이지의 complexId가 naver_id다. 매매(A1)만, 전용 84~85.99㎡에 해당하는 평형 타입을 모두 체크, 낮은 가격순(PRICE_ASC)으로 맞춘 뒤 주소창의 전체 URL을 filtered_url로 적는다. layer= 토큰은 {complexId, articleTradeTypes:['A1'], articlePyeongTypeNumbers:[선택한 타입], articleSortingType:'PRICE_ASC'}를 lz-string으로 압축한 값이다. 타입 목록(types)도 적는다. 필터를 연 뒤 머리의 매물 수와 첫 카드가 그 조건과 맞는지 확인한다."
]
targets, reads = [], []
for i in (1, 2, 3):
    p = os.path.join(D, "naver_setup_batch%d.json" % i)
    mt = datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M")
    for x in json.load(open(p, encoding="utf-8")):
        cid = x["complex_id"]; c = cfg[cid]
        ex = []
        for k, v in x.items():
            if k.startswith("extra"):
                lab, why = EXTRA_LABEL.get(k, (k, ""))
                ex.append({"key": k, "label": lab, "why": why, "types": v.get("type_codes", []), "filtered_url": v["filtered_url"], "show": "note"})
        targets.append({"complex_id": cid, "name": c["name"], "naver_id": str(x["naver_id"]), "naver_name": x["naver_name"],
                        "filtered_url": x["filtered_url"], "types": x["type_codes"], "molit_area_m2": [c["area_min"], c["area_max"]],
                        "extra_reads": ex, "setup_note": x.get("notes", ""), "url_verified": bool(x.get("url_reuse_works"))})
        ra = x["read_at"].replace(" KST", ""); note = x.get("notes", "")
        if ra > mt:
            note = "[read_at 원기록 %s KST가 배치 파일 저장 시각(%s)보다 늦어 저장 시각을 상한으로 표기] " % (ra[11:], mt[11:]) + note
            ra = mt
        r = {"complex_id": cid, **{f: x.get(f) for f in FIELDS}, "read_at": ra + " KST", "notes": note}
        exr = {}
        for k, v in x.items():
            if k.startswith("extra"):
                exr[k] = {**{f: v.get(f) for f in FIELDS}, "read_at": ra + " KST", "notes": v.get("notes", "")}
        if exr: r["extras"] = exr
        reads.append(r)
order = list(cfg)
targets.sort(key=lambda t: order.index(t["complex_id"])); reads.sort(key=lambda r: order.index(r["complex_id"]))
out = {"version": 1, "source": "네이버부동산(fin.land.naver.com)", "created": "2026-12-03",
       "note": "new.land.naver.com은 2026-12-23 종료 → fin.land 주소만 사용. 이 파일이 일일 호가 확인의 유일한 기준(단지·URL·평형·읽는 법).",
       "recipe": RECIPE,
       "daily_output": {"path": "data/naver_daily/YYYY-MM-DD.json",
                        "schema": {"date": "YYYY-MM-DD (KST)", "reads": [{"complex_id": "str", "header_count": "int", "lowest_ask_manwon": "int|null (만원)",
                                   "lowest_dong": "str|null", "lowest_type": "str|null", "lowest_floor": "str|null", "count_at_lowest": "int|null (그룹 1건)",
                                   "second_price_manwon": "int|null", "read_at": "YYYY-MM-DD HH:MM KST", "notes": "str",
                                   "extras": {"<extra key>": "같은 필드(complex_id 제외), extra_reads가 있는 단지만"}}]}},
       "ingest": "python3 ingest_naver.py data/naver_daily/YYYY-MM-DD.json",
       "targets": targets}
json.dump(out, open(os.path.join(HERE, "naver_targets.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump({"date": "2026-12-03", "reads": reads}, open(os.path.join(D, "naver_daily", "2026-12-03.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(targets), "targets;", sum(1 for r in reads if r["notes"].startswith("[read_at")), "read_at 보정")
