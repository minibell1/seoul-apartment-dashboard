"""실제 산출물(data/complexes_data.json · naver_targets.json · notes_log.csv)에 대한 확인: 12-10 추가 9곳·매물 0건·현금청산 규칙. 읽기 전용."""
import csv, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
D = json.load(open(os.path.join(ROOT, "data", "complexes_data.json"), encoding="utf-8")); C = {c["id"]: c for c in D["complexes"]}
T = json.load(open(os.path.join(ROOT, "naver_targets.json"), encoding="utf-8")); TT = {t["complex_id"]: t for t in T["targets"]}
ok = []
def check(n, c, extra=""): ok.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + (" " + str(extra) if extra else ""))
NEW = ["js_parkrio", "bd_sb_hanyang", "bd_sb_hanshin", "bd_sb_woosung", "bd_sb_hyundai", "ys_centerforet", "ys_epyeon", "gc_sur", "md_14"]
check("대표단지 54곳 · 12-10 추가 9곳 모두 있음", len(C) == 54 and all(i in C for i in NEW))
check("12-10 추가 9곳: 84 타깃이 pending 아님 · fin.land URL(tradeTypes=A1) · types 있음 · required_from 2026-12-10",
      all(not TT[i].get("naver_pending") and TT[i]["filtered_url"].startswith("https://fin.land.naver.com/map?") and "tradeTypes=A1" in TT[i]["filtered_url"] and TT[i]["types"] and TT[i].get("required_from") == "2026-12-10" for i in NEW))
check("59 타깃: 12-10 추가 9곳 모두 59 URL 있음(pending_59 없음, 시범우성·시범현대 포함) · fin.land · tradeTypes=A1",
      not [i for i in NEW if TT[i].get("naver_pending_59")] and all(TT[i]["filtered_url_59"].startswith("https://fin.land.naver.com/map?") and "tradeTypes=A1" in TT[i]["filtered_url_59"] for i in NEW))
check("시범우성·시범현대 59: center= 포함 · setup_note_59에 낮은가격순 수동 설정·url_fix 안내",
      all("center=" in TT[i]["filtered_url_59"] and "낮은가격순" in TT[i]["setup_note_59"] and "url_fix" in TT[i]["setup_note_59"] for i in ("bd_sb_woosung", "bd_sb_hyundai")))
check("빌드 nv_state: 12-10 기준 매물 0건(zero) = md_14 84 · 시범우성/시범현대 59, 읽지 않음(unread/url_pending) 없음",
      sorted(c["id"] for c in D["complexes"] if c.get("nv_state") == "zero") == ["md_14"] and sorted(c["id"] for c in D["complexes"] if (c.get("s59") or {}).get("nv_state") == "zero") == ["bd_sb_hyundai", "bd_sb_woosung"]
      and not [c["id"] for c in D["complexes"] if c.get("nv_state") in ("unread", "url_pending") or ((c.get("s59") or {}).get("has59_target") and c["s59"].get("nv_state") in ("unread", "url_pending"))])
check("12-10 추가 9곳 모두 84 첫 읽기(2026-12-10)가 있고 59 읽기는 9곳 모두 있음",
      all(C[i]["naver"] and C[i]["naver"][-1]["d"] == "2026-12-10" and C[i]["s59"]["naver"] and C[i]["s59"]["naver"][-1]["d"] == "2026-12-10" for i in NEW))
z = [C["md_14"]["naver"][-1], C["bd_sb_woosung"]["s59"]["naver"][-1], C["bd_sb_hyundai"]["s59"]["naver"][-1]]
check("매물 0건: 목동 14단지 84·시범우성 59·시범현대 59 최신 읽기가 n=0 · 가격 없음 · 제외 없음(이어쓰기 없음)", all(x["n"] == 0 and x["p"] is None and x["k"] is None and not x["excl"] for x in z), [x["n"] for x in z])
c14 = C["md_14"]["s59"]["naver"][-1]
check("목동 14단지 59: 현금청산·입주권 없음 15억(1428동)은 제외 · 실거주 가능 최저 20.1억", c14["p"] == 201000 and any("현금청산" in (e.get("reason") or "") for e in c14["excl"]), (c14["p"], c14["excl"]))
gs = TT["gc_sur"]["types"]
check("과천 래미안슈르 84: 타입 다섯 개(84.94B·84.94TA 포함)", len(gs) == 5 and all(any(k in t for t in gs) for k in ("84.94B", "84.94TA", "84.96C", "84.96TB", "84.96A")), gs)
hy = C["bd_sb_hyundai"]["naver"][-1]
check("시범현대 84 최저 21.8억(등록 카드 21.8억 유지)", hy["p"] == 218000, hy["p"])
rows = list(csv.DictReader(open(os.path.join(ROOT, "data", "notes_log.csv"), encoding="utf-8-sig")))
dn = [r for r in rows if r["type"] == "data_note" and r["date"] == "2026-12-10"]
check("data_note: 시범 번지 미표시 4곳 · 삼성한신 합침 · 센터포레 효창동 · 둘째 가격 불확실(한양 59·한신 59)",
      all(any(r["complex_id"] == i and "번지" in r["detail"] for r in dn) for i in ("bd_sb_hanyang", "bd_sb_hanshin", "bd_sb_woosung", "bd_sb_hyundai"))
      and any(r["complex_id"] == "bd_sb_hanshin" and "1821" in r["detail"] for r in dn) and any(r["complex_id"] == "ys_centerforet" and "효창동" in r["detail"] for r in dn)
      and any(r["complex_id"] == "bd_sb_hanyang" and r["size"] == "59" and "둘째" in r["detail"] for r in dn) and any(r["complex_id"] == "bd_sb_hanshin" and r["size"] == "59" and "둘째" in r["detail"] for r in dn))
check("notes_log에 역슬래시 따옴표 같은 이스케이프 찌꺼기 없음", all('\\"' not in r["detail"] for r in rows))

# ---- 2026-12-14 새 5곳(메이플 자이·아시아선수촌·잠실장미1차·여의도 대교·여의도 삼익) ----
N5 = {"bp_maple": ("168097", "반포"), "js_asia": ("635", "잠실"), "js_jangmi1": ("389", "잠실"), "yd_daegyo": ("741", "여의도"), "yd_samik": ("746", "여의도")}
check("12-14 새 5곳: 설정·대상·네이버 id·권역·필터 URL(tradeTypes=A1, layer=)·PRICE_ASC 토큰 있음 · pending 아님 · required_from 2026-12-14",
      all(i in C and i in TT and TT[i]["naver_id"] == nid and C[i]["region"] == reg and not TT[i].get("naver_pending") and TT[i]["url_verified"] is True
          and TT[i]["filtered_url"].startswith("https://fin.land.naver.com/map?") and "tradeTypes=A1" in TT[i]["filtered_url"] and "layer=" in TT[i]["filtered_url"]
          and TT[i].get("required_from") == "2026-12-14" for i, (nid, reg) in N5.items()))
check("12-14 새 5곳: 평형(메이플 84·59, 나머지 84 대체)과 59 대상은 메이플만", C["bp_maple"]["area"] == [84, 85.99] and TT["bp_maple"]["has59"] is True and TT["bp_maple"]["filtered_url_59"] and not TT["bp_maple"].get("naver_pending_59")
      and TT["js_jangmi1"]["molit_area_m2"] == [82, 82.99] and TT["yd_daegyo"]["molit_area_m2"] == [95, 95.99] and TT["js_asia"]["molit_area_m2"] == [99, 99.99] and TT["yd_samik"]["molit_area_m2"] == [122, 123.99]
      and not any(TT[i].get("has59") for i in ("js_asia", "js_jangmi1", "yd_daegyo", "yd_samik")))
check("12-14 새 5곳: 실거래(박스 보관 raw_molit)가 들어 있고 호가는 아직 읽기 전 → nv_state unread(수집 예정), 12-13 호가 기준일 유지",
      all(C[i]["stats"]["n"] > 0 and C[i]["nv_state"] == "unread" and not C[i]["naver"] for i in N5) and C["bp_maple"]["s59"]["nv_state"] == "unread" and D["meta"]["naver_last_date"] == "2026-12-13")
check("12-14 새 5곳: 재건축 배지 4곳(메이플 자이는 신축이라 없음)", all(C[i].get("redev") and C[i]["redev"]["type"] == "재건축" for i in ("js_asia", "js_jangmi1", "yd_daegyo", "yd_samik")) and not C["bp_maple"].get("redev"))
print("RESULT", sum(1 for _, c in ok if c), "/", len(ok)); sys.exit(0 if all(c for _, c in ok) else 1)
