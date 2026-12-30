#!/usr/bin/env python3
"""make_daily_work.py / 생성되는 merge_MMDD.py 검사. 임시 폴더에서만 돌고 실제 data/는 건드리지 않음."""
import copy, json, os, shutil, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import make_daily_work as M
res = []
def check(n, c, extra=""):
    res.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (" " + str(extra) if extra else ""))

T = json.load(open(os.path.join(ROOT, "naver_targets.json"), encoding="utf-8"))
jobs, skipped = M.jobs_from_targets(T)
b = M.split(jobs)
check("pending 없음(시범우성·시범현대 59 URL도 12-10 15:55에 반영, 12-14 새 5곳 URL 반영) → 90건(53 84 + 37 59(2026-12-30 유사 평형 4곳 추가); 2026-12-27 매물 계속 0건인 목동14 84·시범우성 59·시범현대 59 제외, 12-24 래미안파인탑 59 자리 64㎡)", sorted(skipped) == [('bd_sb_hyundai', 59), ('bd_sb_woosung', 59), ('md_14', 84)] and len(jobs) == 90 and sum(j["size"] == 84 for j in jobs) == 53 and sum(j["size"] == 59 for j in jobs) == 37, (skipped, len(jobs)))
TP = copy.deepcopy(T)   # 가상: 아직 읽는 59 슬롯 2곳(래미안원베일리·아크로리버파크 59)이 URL 없음(pending)인 상태
# (2026-12-27 전에는 시범우성·시범현대 59를 썼으나, 두 슬롯은 매물 계속 0건으로 호가 대상에서 빠져 지문이 바뀌지 않음)
for c in TP["targets"]:
    if c["complex_id"] in ("bp_onebailey", "bp_acro"):
        c["naver_pending_59"] = True; c["filtered_url_59"] = ""
jobsP, skippedP = M.jobs_from_targets(TP)
check("가상 pending 2건(원베일리·아크로 59)은 작업에서 빠짐 → 88건", sorted(skippedP) == [("bd_sb_hyundai", 59), ("bd_sb_woosung", 59), ("bp_acro", 59), ("bp_onebailey", 59), ("md_14", 84)] and len(jobsP) == 88, (skippedP, len(jobsP)))
check("90건: 10묶음 · 앞 절반 45 → 10:00(in_1..5) 45건 · 11:00/13:00(in_6..10) 45건 · 묶음 9,9,9,9,9 | 9,9,9,9,9", len(b) == 10 and sum(map(len, b[:5])) == 45 and sum(map(len, b[5:])) == 45 and [len(x) for x in b] == [9, 9, 9, 9, 9, 9, 9, 9, 9, 9], [len(x) for x in b])
check("88건(가상 pending 2건 포함, 호가 제외 3슬롯): 44/44 · 묶음 9,9,9,9,8 | 9,9,9,9,8", [len(x) for x in M.split(jobsP)] == [9, 9, 9, 9, 8, 9, 9, 9, 9, 8], [len(x) for x in M.split(jobsP)])
def _sizes0(n):
    return [len(x) for x in M.split([{}] * n)]
check("64건(예전 하루치): 32/32 · 묶음 7,7,6,6,6 | 7,7,6,6,6", _sizes0(64) == [7, 7, 6, 6, 6, 7, 7, 6, 6, 6], _sizes0(64))

old = []
for i in range(1, 9):
    old += json.load(open(os.path.join(ROOT, "data", "work_1210", "in_%d.json" % i), encoding="utf-8"))
new = [j for x in b for j in x]
_oldk = [(j["complex_id"], j["size"]) for j in old]
_sub = [j for j in new if (j["complex_id"], j["size"]) in set(_oldk)]
# 2026-12-24: 래미안파인탑 84 setup_note 끝에 59 자리 64㎡ 추적 메모를 덧붙임(사용자 요청) → 그 단지의 setup_note만 빼고 비교
_strip = lambda L: [{k: v for k, v in j.items() if not (k == "setup_note" and j["complex_id"] == "js_finetop")} for j in L]
check("12-10 작업 64건은 내용(URL·types 등)·상대 순서가 그대로 새 목록에 들어 있음", _strip(_sub) == _strip(old) and len(new) == 90, (len(_sub), len(new)))

T2 = copy.deepcopy(T)
for c in T2["targets"]:
    c.pop("naver_pending", None); c.pop("naver_pending_59", None)
    c["filtered_url"] = c.get("filtered_url") or "https://fin.land.naver.com/map?layer=" + "N" * 60 + "&tradeTypes=A1"
    c["filtered_url_59"] = c.get("filtered_url_59") or "https://fin.land.naver.com/map?layer=" + "N" * 60 + "&tradeTypes=A1"
jobs2, sk2 = M.jobs_from_targets(T2)
try:
    b2 = M.split(jobs2); _split_err = None
except SystemExit as e:
    b2 = None; _split_err = str(e)
check("URL이 모두 있으면 90건(53 84 + 37 59, 호가 제외 3슬롯 빠짐)", sorted(sk2) == [('bd_sb_hyundai', 59), ('bd_sb_woosung', 59), ('md_14', 84)] and len(jobs2) == 90 and sum(j["size"] == 84 for j in jobs2) == 53, len(jobs2))
check("90건: 멈추지 않고 10묶음 · 45/45 · 묶음 9,9,9,9,9 | 9,9,9,9,9", b2 is not None and [len(x) for x in b2] == [9, 9, 9, 9, 9, 9, 9, 9, 9, 9] and sum(map(len, b2[:5])) == 45 and sum(map(len, b2[5:])) == 45, _split_err or [len(x) for x in b2])
def _sizes(n):
    try:
        return [len(x) for x in M.split([{}] * n)]
    except SystemExit:
        return None
check("홀수 65건: 앞 절반 ceil(65/2)=33 / 뒤 32", _sizes(65) is not None and sum(_sizes(65)[:5]) == 33 and sum(_sizes(65)[5:]) == 32, _sizes(65))
check("90건: 45/45 허용", _sizes(90) is not None and sum(_sizes(90)[:5]) == 45 and sum(_sizes(90)[5:]) == 45, _sizes(90))
check("91건: 한도 초과로 멈춤", _sizes(91) is None)
check("모든 작업이 순서대로 한 번씩 들어감(90건)", b2 is not None and [j for x in b2 for j in x] == jobs2)

# 생성 → merge: 임시 루트에서
tmp = tempfile.mkdtemp(prefix="dwtest_")
try:
    os.makedirs(os.path.join(tmp, "data", "work_1210"))
    shutil.copy(os.path.join(ROOT, "read_instructions_template.md"), tmp)
    shutil.copy(os.path.join(ROOT, "make_daily_work.py"), tmp)
    json.dump(T, open(os.path.join(tmp, "naver_targets.json"), "w", encoding="utf-8"), ensure_ascii=False)
    r = subprocess.run([sys.executable, "make_daily_work.py", "2026-12-11"], cwd=tmp, capture_output=True, text=True)
    D = os.path.join(tmp, "data", "work_1211")
    check("생성: in_1..in_10 · out_1..out_10 · READ_INSTRUCTIONS · merge_1211.py", r.returncode == 0 and all(os.path.exists(os.path.join(D, f)) for f in
          ["in_%d.json" % i for i in range(1, 11)] + ["out_%d.json" % i for i in range(1, 11)] + ["READ_INSTRUCTIONS.md", "merge_1211.py"]), r.stderr[-300:])
    r2 = subprocess.run([sys.executable, "make_daily_work.py", "2026-12-11"], cwd=tmp, capture_output=True, text=True)
    check("이미 있으면 덮어쓰지 않음(--force 필요)", r2.returncode == 2)
    # merge: 읽기 없음 → 실패
    r3 = subprocess.run([sys.executable, "data/work_1211/merge_1211.py"], cwd=tmp, capture_output=True, text=True)
    check("merge: 읽기 없으면 실패(1)", r3.returncode == 1 and "need 90" in r3.stdout, r3.stdout[-200:])
    # 12-10 실제 읽기(84 49건 + 59 31건; 59 URL 없는 시범우성·시범현대 제외)를 날짜만 바꿔 넣기
    outs = []
    for x in json.load(open(os.path.join(ROOT, "data", "naver_daily", "2026-12-10.json"), encoding="utf-8"))["reads"]:
        outs.append(dict(copy.deepcopy(x), size=84))
    for x in json.load(open(os.path.join(ROOT, "data", "naver_daily59", "2026-12-10.json"), encoding="utf-8"))["reads"]:
        outs.append(dict(copy.deepcopy(x), size=59))
    # 12-10 읽기에 없는 작업(12-14에 추가한 새 5곳 6건)은 같은 크기의 읽기를 복제해 단지 id만 바꿔 채움(가상)
    _have = {(x["complex_id"], x["size"]) for x in outs}
    for _j in jobs:
        if (_j["complex_id"], _j["size"]) not in _have:
            _tpl = next(x for x in outs if x["size"] == _j["size"])
            outs.append(dict(copy.deepcopy(_tpl), complex_id=_j["complex_id"]))
    check("생성된 READ_INSTRUCTIONS에 현금청산·입주권 없음 제외 규칙 포함", "현금청산" in open(os.path.join(D, "READ_INSTRUCTIONS.md"), encoding="utf-8").read())
    for x in outs:
        x["read_at"] = x["read_at"].replace("2026-12-10", "2026-12-11")
    json.dump(outs, open(os.path.join(D, "out_1.json"), "w", encoding="utf-8"), ensure_ascii=False)
    os.makedirs(os.path.join(tmp, "data", "naver_daily")); os.makedirs(os.path.join(tmp, "data", "naver_daily59"))
    r4 = subprocess.run([sys.executable, "data/work_1211/merge_1211.py", "--write"], cwd=tmp, capture_output=True, text=True)
    d84 = json.load(open(os.path.join(tmp, "data", "naver_daily", "2026-12-11.json"), encoding="utf-8")) if os.path.exists(os.path.join(tmp, "data", "naver_daily", "2026-12-11.json")) else {"reads": []}
    d59 = json.load(open(os.path.join(tmp, "data", "naver_daily59", "2026-12-11.json"), encoding="utf-8")) if os.path.exists(os.path.join(tmp, "data", "naver_daily59", "2026-12-11.json")) else {"reads": []}
    check("merge: 호가 제외 3슬롯 빠짐 → 53+37=90건이면 통과·기록", r4.returncode == 0 and len(d84["reads"]) == 53 and len(d59["reads"]) == 37, r4.stdout[-300:])
    # 가상: 시범우성·시범현대 59가 pending이면 그 둘은 요구하지 않음(80건)
    json.dump(TP, open(os.path.join(tmp, "naver_targets.json"), "w", encoding="utf-8"), ensure_ascii=False)
    r5 = subprocess.run([sys.executable, "data/work_1211/merge_1211.py"], cwd=tmp, capture_output=True, text=True)
    check("merge: pending 2건(가상)은 요구하지 않음 → 89건 중 87건이면 통과", r5.returncode == 0, r5.stdout[-200:])
    # ---- jobs_check.json / --check ----
    def run(*args):
        return subprocess.run([sys.executable, "make_daily_work.py", *args], cwd=tmp, capture_output=True, text=True)
    def chk():
        return json.load(open(os.path.join(D, "jobs_check.json"), encoding="utf-8"))
    json.dump(T, open(os.path.join(tmp, "naver_targets.json"), "w", encoding="utf-8"), ensure_ascii=False)  # 실제 targets(pending 없음)
    c0 = chk()
    check("생성 시 jobs_check.json 기록 · 지문(단지 수 54·읽기 90·해시) · pass true", c0["fingerprint"]["complex_count"] == 54 and c0["fingerprint"]["read_count"] == 90 and len(c0["fingerprint"]["jobs_sha256"]) == 64 and c0["pass"] is True, c0["fingerprint"])
    rc = run("2026-12-11", "--check")
    check("--check: 지문이 같으면 0", rc.returncode == 0 and "CHECK OK" in rc.stdout, rc.stdout[-200:])
    # 대상이 바뀌면(가상 pending 2건) 지문 불일치 → 0이 아님
    json.dump(TP, open(os.path.join(tmp, "naver_targets.json"), "w", encoding="utf-8"), ensure_ascii=False)
    rc = run("2026-12-11", "--check")
    check("--check: naver_targets가 바뀌면 0이 아님", rc.returncode != 0 and "CHECK FAIL" in rc.stdout, rc.stdout[-200:])
    # ---- --force 재생성: out 유지, 중복·orphan 표시 ----
    out_before = {i: open(os.path.join(D, "out_%d.json" % i), encoding="utf-8").read() for i in range(1, 11)}
    # 중복: out_2에 out_1의 첫 읽기를 한 번 더 / orphan: 목록에 없는 단지 읽기
    o1 = json.load(open(os.path.join(D, "out_1.json"), encoding="utf-8"))
    dup_read = copy.deepcopy(o1[0])
    json.dump([dup_read, {"complex_id": "zz_removed", "size": 84, "read_at": "2026-12-11 10:00 KST"}], open(os.path.join(D, "out_2.json"), "w", encoding="utf-8"), ensure_ascii=False)
    rf = run("2026-12-11", "--force")
    c1 = chk()
    dk = "%s|%s|2026-12-11" % (dup_read["complex_id"], dup_read["size"])
    check("--force: in_* 다시 씀, out 파일은 그대로", rf.returncode == 0 and json.load(open(os.path.join(D, "out_1.json"), encoding="utf-8")) == outs, rf.stdout[-200:])
    check("--force 뒤 jobs_check: 중복 표시", dk in c1["duplicates"] and c1["duplicates"][dk]["count"] == 2 and c1["checks"]["no_duplicate_out_reads"] is False, c1["duplicates"])
    check("--force 뒤 jobs_check: 목록에 없는 읽기 orphan 표시 · pass false", any(o["complex_id"] == "zz_removed" for o in c1["orphans"]) and c1["pass"] is False, c1["orphans"])
    check("--force 뒤 지문 = 바뀐 targets(가상 pending 2건 → 88건)", c1["fingerprint"]["read_count"] == 88, c1["fingerprint"])
    rc = run("2026-12-11", "--check")
    check("--check: --force로 다시 만든 뒤 현재 targets와 같으면 0", rc.returncode == 0, rc.stdout[-200:])
    rm = subprocess.run([sys.executable, "data/work_1211/merge_1211.py"], cwd=tmp, capture_output=True, text=True)
    check("merge: 중복이 있으면 거부하고 어느 것인지 알림", rm.returncode == 1 and "중복" in rm.stdout and dup_read["complex_id"] in rm.stdout, rm.stdout[-300:])
    # 중복 제거 → merge 진행(누락 때문에 여전히 실패할 수 있으나 '중복' 문구는 없어야 함)
    json.dump([], open(os.path.join(D, "out_2.json"), "w", encoding="utf-8"))
    rm = subprocess.run([sys.executable, "data/work_1211/merge_1211.py"], cwd=tmp, capture_output=True, text=True)
    check("merge: 중복을 없애면 중복 거부 문구 없음", "거부: 같은 단지" not in rm.stdout, rm.stdout[-200:])
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("RESULT %d / %d" % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
