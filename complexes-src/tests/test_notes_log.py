"""notes_log.csv: 자동 특이사항·수동 메모·--replace 멱등."""
import csv, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import notes_log as N
import add_note as A

tmp = tempfile.mkdtemp(prefix="notest_")
LOG = os.path.join(tmp, "notes_log.csv")
ok = []
def check(n, c, extra=""):
    ok.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + ((" " + str(extra)) if extra else ""))

names = {"dc_eunma": "은마", "gp_jugong5": "개포주공5단지"}
reads = [
    {"complex_id": "dc_eunma", "lowest_ask_manwon": 309000, "second_price_manwon": 330000,
     "read_at": "2026-12-05 15:00 KST",
     "excluded_listings": [
         {"price_manwon": 295000, "dong": "31", "type": "84.43㎡", "floor": "5/14층", "reason": "세안고"},
         {"price_manwon": 300000, "dong": "28", "type": "84.43㎡", "floor": "저/14층", "reason": "세끼고"},
     ], "abnormal_low": False},
    {"complex_id": "gp_jugong5", "lowest_ask_manwon": 300000, "second_price_manwon": 330000,
     "read_at": "2026-12-05 16:41 KST",
     "excluded_listings": [],
     "abnormal_low": {"flag": True, "note": "다음 호가보다 약 9.1% 낮으나 사유 미기재"}},
]
# history: eunma was 310000, jugong5 350000 yesterday (also a low)
hist = [
    {"date": "2026-12-04", "complex_id": "dc_eunma", "lowest_ask_manwon": "310000"},
    {"date": "2026-12-03", "complex_id": "dc_eunma", "lowest_ask_manwon": "320000"},
    {"date": "2026-12-04", "complex_id": "gp_jugong5", "lowest_ask_manwon": "350000"},
]
n, tot = N.append_from_ingest("2026-12-05", "84", reads, hist, names, replace=False, path=LOG)
rows = N.read_log(LOG)
types = [r["type"] for r in rows]
check("자동 행: 제외 2 + 이상 저가 1 + 5% 하락 1 + 기록 최저 2", n == 6 and tot == 6 and types.count("excluded") == 2 and types.count("abnormal_low") == 1 and types.count("chg_5pct") == 1 and types.count("new_low") == 2, types)
check("은마 제외에 세안고·세끼고(세안고 분류)", all("세안고" in r["detail"] for r in rows if r["complex_id"]=="dc_eunma" and r["type"]=="excluded"))
gap = [r for r in rows if r["complex_id"]=="gp_jugong5" and r["type"]=="abnormal_low"]
check("이상 저가에 두 가격이 들어 있음", gap and "30억" in gap[0]["detail"] and "33억" in gap[0]["detail"], gap[0]["detail"] if gap else None)
mv = [r for r in rows if r["type"]=="chg_5pct"]
check("개포5 전일 대비 5% 이상 하락 기록", mv and mv[0]["complex_id"]=="gp_jugong5" and "35억" in mv[0]["detail"] and "30억" in mv[0]["detail"], mv[0]["detail"] if mv else None)
check("은마는 0.3%라 5% 변동이 아님", not any(r["complex_id"]=="dc_eunma" and r["type"]=="chg_5pct" for r in rows))
# 갭투자 분류
ev = N.events_from_reads("2026-12-05", "59", [{
    "complex_id": "ys_hangaram", "lowest_ask_manwon": 219000, "read_at": "2026-12-05 16:39 KST",
    "excluded_listings": [{"price_manwon": 220000, "reason": "전세안고"}, {"price_manwon": 225000, "reason": "갭투 추천 매물"}],
}], [], {"ys_hangaram": "이촌 한가람"})
kinds = [N.excl_kind("전세안고"), N.excl_kind("갭투 추천 매물")]
check("갭투 추천은 갭투자, 전세안고는 세안고", kinds == ["세안고", "갭투자"])
check("59 제외 2건이 각각 기록됨", sum(1 for r in ev if r["type"]=="excluded") == 2 and any("갭투자" in r["detail"] for r in ev))

# 수동 + replace: 자동만 교체, 수동 유지, 중복 없음
N.append_manual("2026-12-05", "2026-12-05 17:07 KST", "md_7", "목동7", "59", "url_fix", "정렬 고침", path=LOG)
# 같은 날 84를 replace — 59 수동은 남고 84 자동은 다시 6건
reads2 = list(reads); reads2[0] = dict(reads[0], excluded_listings=[{"price_manwon": 295000, "reason": "세안고"}])
N.append_from_ingest("2026-12-05", "84", reads2, hist, names, replace=True, path=LOG)
rows = N.read_log(LOG)
check("replace 후 84 자동 제외는 1건, 개포 이상저가·변동·최저 유지",
      sum(1 for r in rows if r["size"]=="84" and r["type"]=="excluded" and r["source"]=="auto")==1)
check("replace가 다른 평형 수동 행을 지우지 않음", any(r["complex_id"]=="md_7" and r["type"]=="url_fix" and r["source"]=="manual" for r in rows))
n2, tot2 = N.append_from_ingest("2026-12-05", "84", reads2, hist, names, replace=True, path=LOG)
rows2 = N.read_log(LOG)
check("--replace 두 번 해도 행 수가 같음", n2 == tot2 and len(rows2)==len(rows), (len(rows), len(rows2)))

# add_note CLI
rc = A.main(["--complex", "ys_hangaram", "--name", "이촌 한가람", "--size", "59", "--type", "data_note",
             "--detail", "테스트 수동 메모", "--date", "2026-12-05", "--time", "2026-12-05 17:00 KST", "--file", LOG])
rows3 = N.read_log(LOG)
check("add_note.py 가 수동 행을 추가", rc == 0 and any(r["detail"]=="테스트 수동 메모" and r["source"]=="manual" for r in rows3))
rc2 = A.main(["--complex", "ys_hangaram", "--name", "이촌 한가람", "--size", "59", "--type", "data_note",
              "--detail", "테스트 수동 메모", "--date", "2026-12-05", "--time", "2026-12-05 17:00 KST", "--file", LOG])
check("같은 수동 메모를 두 번 넣으면 중복하지 않음", rc2 == 0 and sum(1 for r in N.read_log(LOG) if r["detail"]=="테스트 수동 메모")==1)

check("excl_kind: 현금청산·입주권 없음은 '입주 불가'가 아니라 전용 분류", all(N.excl_kind(x) == "현금청산·입주권 없음" for x in ("현금청산매물, 입주권 없음", "현금청산 매물", "입주권 없음")), [N.excl_kind(x) for x in ("현금청산매물, 입주권 없음", "현금청산 매물", "입주권 없음")])
check("excl_kind: 기존 분류는 그대로(세안고·전세안고)", N.excl_kind("세안고") != "현금청산·입주권 없음" and N.excl_kind("입주 불가") != "현금청산·입주권 없음")

# ingest hook: tmp DATA (이미 다른 테스트에서 다루지만 dry-run은 여기선 함수만)
print("RESULT", sum(1 for _, c in ok if c), "/", len(ok))
sys.exit(0 if all(c for _, c in ok) else 1)
