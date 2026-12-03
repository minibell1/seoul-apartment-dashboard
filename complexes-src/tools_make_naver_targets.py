"""1회용: data/naver_setup_batch{1,2,3}.json(2026-12-03 fin.land 초기 설정) → naver_targets.json + data/naver_daily/2026-12-03.json(시드).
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
    "1. filtered_url을 그대로 연다(fin.land.naver.com, 매매 A1 · 해당 평형 체크 · 낮은 가격순 PRICE_ASC가 layer= 토큰에 들어 있음). 필터를 손으로 바꾸지 않는다.",
    "2. 목록 머리의 '매물 N'을 header_count로 적는다(필터 적용 후 숫자).",
    "3. 첫 카드의 가격 범위 중 낮은 쪽을 lowest_ask_manwon(만원 정수, 45억=450000, 45억5,000=455000)으로 적는다.",
    "4. 그 카드의 동·타입(예: 112B㎡ (전용84.98B))·층(예: 7/15층, 저/12층)을 lowest_dong / lowest_type / lowest_floor로 적는다.",
    "5. 정확히 그 최저가로 시작하는 카드 수를 count_at_lowest로 센다. 여러 중개사가 함께 올린 묶음(그룹) 카드는 1건으로 센다.",
    "6. 최저가와 다른 첫 가격(두 번째로 낮은 서로 다른 가격)을 second_price_manwon으로 적는다. 없으면 null.",
    "7. 매물이 0건이면 header_count=0, 가격·동·층·count는 null.",
    "8. extra_reads가 있는 단지는 그 URL도 같은 방법으로 읽어 extras.<key>에 넣는다(본 시리즈와 섞지 않음).",
    "9. read_at은 실제로 화면을 읽은 시각(KST, 'YYYY-MM-DD HH:MM KST'). 추정·보정한 값을 넣지 않는다. 화면이 안 열리면 그 단지는 빼지 말고 notes에 사유를 적은 뒤 사람에게 알린다(27개가 모두 있어야 반영됨).",
    "10. 비공개 API·내부 엔드포인트는 쓰지 않는다. 일반 브라우저 열람만.",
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
