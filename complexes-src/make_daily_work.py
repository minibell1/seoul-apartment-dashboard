#!/usr/bin/env python3
"""매일 네이버 호가 읽기 작업 폴더 data/work_MMDD/ 를 naver_targets.json에서 만든다(10개 묶음 in_1..in_10).

 - 작업 = 단지별 84 한 건 + has59 단지 59 한 건. 순서는 naver_targets.json 순서(84 다음 59).
 - 네이버 URL이 아직 없는(pending) 대상은 뺀다: 84는 naver_pending이고 filtered_url·naver_id가 없을 때,
   59는 naver_pending_59이고 filtered_url_59가 없을 때. URL이 들어오면 자동으로 포함된다.
 - 나누기: 항상 10묶음. in_1..in_5 = 10:00 읽기 = 앞쪽 ceil(n/2)건, in_6..in_10 = 11:00/13:00 읽기 = 나머지. 각 절반 안에서 5묶음에 고르게 나눔.
   예: 64건 → 32/32(7,7,6,6,6 | 7,7,6,6,6), 82건 → 41/41(9,8,8,8,8 | 9,8,8,8,8). 91건 이상이면 멈춤(한 번에 45건 한도).
 - 출력: in_1..in_10.json(작업 목록), out_1..out_10.json(빈 배열, 이미 있으면 그대로 둠), READ_INSTRUCTIONS.md(read_instructions_template.md를 바탕으로 날짜·묶음 수 바꿈),
   merge_MMDD.py(out_*.json → naver_daily / naver_daily59, pending 제외한 대상이 모두 있을 때만 씀).
사용: cd complexes && python3 make_daily_work.py 2026-12-11 [--dry-run] [--force]
  --dry-run: 파일 쓰지 않고 나누기만 보여 줌.  --force: 이미 있는 in_*.json도 다시 씀.
"""
import argparse, datetime, glob, hashlib, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
NBATCH = 10; NFIRST = 5; MAX_READS = 90
TEMPLATE_INSTR = os.path.join(HERE, "read_instructions_template.md")  # 읽기 규칙 원문(현금청산·입주권 없음 포함). 규칙을 바꿀 때는 이 파일을 고침

def pending84(t): return bool(t.get("naver_pending") and not (t.get("filtered_url") or t.get("naver_id")))
def pending59(t): return bool(t.get("naver_pending_59") and not t.get("filtered_url_59"))
# 2026-12-27: 매물이 계속 0건인 슬롯은 ask_off_84 / ask_off_59 = true 로 읽기 대상에서 뺌(단지·실거래는 유지).
def off84(t): return bool(t.get("ask_off_84"))
def off59(t): return bool(t.get("ask_off_59"))

def jobs_from_targets(T):
    jobs, skipped = [], []
    for c in T["targets"]:
        cid = c["complex_id"]
        if off84(c):
            skipped.append((cid, 84))
        elif pending84(c):
            skipped.append((cid, 84))
        else:
            j = {"complex_id": cid, "name": c["name"], "naver_name": c.get("naver_name"), "naver_id": c.get("naver_id"), "size": 84,
                 "url": c["filtered_url"], "types": c.get("types"), "extra_reads": c.get("extra_reads") or None, "setup_note": c.get("setup_note")}
            jobs.append(j)
        if c.get("has59"):
            if off59(c):
                skipped.append((cid, 59))
            elif pending59(c):
                skipped.append((cid, 59))
            else:
                jobs.append({"complex_id": cid, "name": c["name"], "naver_name": c.get("naver_name"), "naver_id": c.get("naver_id"), "size": 59,
                             "url": c.get("filtered_url_59"), "types": c.get("types_59"), "setup_note": c.get("setup_note_59")})
    return jobs, skipped

def split(jobs):
    """항상 10묶음. 앞 5묶음(in_1..in_5, 10:00)은 앞쪽 ceil(n/2)건, 뒤 5묶음(in_6..in_10, 11:00/13:00)은 나머지.
    각 절반 안에서는 5묶음에 고르게 나눔(큰 묶음이 앞). 91건 이상이면 멈춤(한 번에 45건 한도 × 2)."""
    n = len(jobs)
    if n > MAX_READS:
        raise SystemExit("작업 %d건은 한도 %d건(한 번에 %d건 × 2)을 넘음 — 묶음 수나 한도를 바꿔야 함" % (n, MAX_READS, MAX_READS // 2))
    def even(total, k):
        a, b = divmod(total, k)
        return [a + (1 if i < b else 0) for i in range(k)]
    first = -(-n // 2)  # ceil(n/2)
    sizes = even(first, NFIRST) + even(n - first, NBATCH - NFIRST)
    out, k = [], 0
    for s in sizes:
        out.append(jobs[k:k + s]); k += s
    return out

def fingerprint(T, jobs):
    """현재 naver_targets.json의 비-pending 작업 지문: 단지 수, 읽기 수, (id·크기·URL·types·extra_reads) 해시."""
    rows = [[j["complex_id"], j["size"], j.get("url"), j.get("types"), j.get("extra_reads")] for j in jobs]
    h = hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return {"complex_count": len(T["targets"]), "read_count": len(jobs), "jobs_sha256": h}

def scan_outputs(D, date, jobs):
    """out_*.json을 읽어 (단지, 크기, 날짜)별 중복과 작업 목록에 없는 읽기(orphan)를 찾는다. out 파일은 고치지 않는다."""
    keys = {(j["complex_id"], j["size"]) for j in jobs}
    seen = {}; dups = {}; orphans = []; bad_files = []
    for f in sorted(glob.glob(os.path.join(D, "out_*.json")), key=lambda p: [int(x) for x in re.findall(r"\d+", os.path.basename(p))] or [0]):
        try:
            arr = json.load(open(f, encoding="utf-8"))
        except Exception as e:
            bad_files.append("%s: %s" % (os.path.basename(f), e)); continue
        for x in arr if isinstance(arr, list) else []:
            cid, size = x.get("complex_id"), x.get("size")
            k = (cid, size, date)  # 폴더 = 하루치라 날짜는 폴더 날짜(merge와 같은 기준). read_at이 다른 날이면 merge가 bad로 따로 잡음
            seen.setdefault(k, []).append(os.path.basename(f))
            if (cid, size) not in keys:
                orphans.append({"complex_id": cid, "size": size, "read_at": x.get("read_at"), "file": os.path.basename(f)})
    for k, files in seen.items():
        if len(files) > 1:
            dups["%s|%s|%s" % k] = {"count": len(files), "files": files}
    return dups, orphans, bad_files, len(seen)

def read_in_jobs(D):
    out = []
    for i in range(1, NBATCH + 1):
        p = os.path.join(D, "in_%d.json" % i)
        if os.path.exists(p):
            out += json.load(open(p, encoding="utf-8"))
    return out

def build_check(D, date, T, jobs, batches):
    fp = fingerprint(T, jobs)
    in_jobs = read_in_jobs(D)
    in_keys = [(j["complex_id"], j["size"]) for j in in_jobs]
    want = [(j["complex_id"], j["size"]) for j in jobs]
    missing = [list(k) for k in want if k not in set(in_keys)]
    in_dup = sorted({"%s|%s" % k for k in in_keys if in_keys.count(k) > 1})
    in_extra = [list(k) for k in in_keys if k not in set(want)]
    same = in_jobs == jobs  # 순서·URL·types까지 같아야 함
    dups, orphans, bad_files, n_out = scan_outputs(D, date, jobs)
    checks = {"fingerprint_matches_in_files": same, "no_missing": not missing, "no_duplicate_in_files": not in_dup,
              "no_duplicate_out_reads": not dups, "no_orphan_out_reads": not orphans, "out_files_readable": not bad_files}
    return {"date": date, "written_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M KST"), "fingerprint": fp,
            "batches": [len(b) for b in batches],
            "run_1000_reads": sum(len(b) for b in batches[:NFIRST]), "run_1100_1300_reads": sum(len(b) for b in batches[NFIRST:]),
            "checks": checks, "missing_in_files": missing, "duplicate_in_files": in_dup, "in_files_not_in_targets": in_extra,
            "duplicates": dups, "orphans": orphans, "bad_out_files": bad_files, "out_reads_distinct": n_out,
            "pass": all(checks.values())}

def mmdd(date):
    return date[5:7] + date[8:10]

MERGE = '''#!/usr/bin/env python3
"""{date} out_*.json 읽기 결과를 naver_daily / naver_daily59 파일로 합친다(완전할 때만 쓴다).
대상 = naver_targets.json 중 네이버 URL이 있는 것(pending 제외). make_daily_work.py가 만든 파일.
사용: cd complexes && python3 data/work_{mmdd}/merge_{mmdd}.py [--write]"""
import json,glob,sys,re
DATE='{date}'
B='data/work_{mmdd}/'
T=json.load(open('naver_targets.json'))['targets']
p84=lambda c: bool(c.get("ask_off_84")) or bool(c.get("naver_pending") and not (c.get("filtered_url") or c.get("naver_id")))
p59=lambda c: bool(c.get("ask_off_59")) or bool(c.get("naver_pending_59") and not c.get("filtered_url_59"))
need84=[c['complex_id'] for c in T if not p84(c)]; need59=[c['complex_id'] for c in T if c.get('has59') and not p59(c)]
skipped=[(c['complex_id'],84) for c in T if p84(c)]+[(c['complex_id'],59) for c in T if c.get('has59') and p59(c)]
got={{}}; dup=[]; bad=[]
for f in sorted(glob.glob(B+'out_*.json')):
    for x in json.load(open(f)):
        if not re.fullmatch(DATE+r' \\d\\d:\\d\\d KST',x.get('read_at','')): bad.append((f,x['complex_id'],x['size'],x.get('read_at'))); continue
        k=(x['complex_id'],x['size'])
        if k in got: dup.append(k)
        got[k]=x
miss=[(i,84) for i in need84 if (i,84) not in got]+[(i,59) for i in need59 if (i,59) not in got]
extra=[k for k in got if k not in set((i,84) for i in need84)|set((i,59) for i in need59)]
print('have',len(got),'need',len(need84)+len(need59),'(84 %d + 59 %d)'%(len(need84),len(need59)),'missing',miss,'bad_read_at',bad,'dups',dup,'skipped_pending',skipped,'not_a_target',extra)
if dup:
    print('거부: 같은 단지·크기 읽기가 두 번 이상 있음(중복) — 합치지 않음:', ', '.join('%s %s'%(c,z) for c,z in sorted(set(dup))))
if miss or bad or dup: sys.exit(1)
def clean(x): return {{k:v for k,v in x.items() if k!='size'}}
for size,need,path in ((84,need84,'data/naver_daily/%s.json'%DATE),(59,need59,'data/naver_daily59/%s.json'%DATE)):
    out={{'date':DATE,'reads':[clean(got[(i,size)]) for i in need]}}
    if '--write' in sys.argv: json.dump(out,open(path,'w'),ensure_ascii=False,indent=1); print('wrote',path,len(out['reads']))
'''

def instructions(date, batches):
    txt = open(TEMPLATE_INSTR, encoding="utf-8").read()
    if "현금청산" not in txt:
        raise SystemExit("read_instructions_template.md에 현금청산·입주권 없음 제외 규칙이 없음")
    mm = mmdd(date)
    txt = txt.replace("2026-12-10", date).replace("work_1210", "work_" + mm)
    n = sum(len(b) for b in batches); n84 = sum(1 for b in batches for j in b if j["size"] == 84)
    lines = txt.split("\n")
    for i, l in enumerate(lines):
        if l.startswith("Jobs:"):
            lines[i] = ("Jobs: /workspace/seoul-dashboard/complexes/data/work_%s/in_1.json ... in_%d.json (%d batches, %d reads = %d size-84 + %d size-59). "
                        "Run 1 (10:00): in_1..in_%d (%d reads). Run 2 (11:00, retry 13:00): in_%d..in_%d (%d reads)."
                        % (mm, NBATCH, NBATCH, n, n84, n - n84, NFIRST, sum(len(b) for b in batches[:NFIRST]), NFIRST + 1, NBATCH, sum(len(b) for b in batches[NFIRST:])))
    return "\n".join(lines)

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("date"); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--force", action="store_true")
    ap.add_argument("--check", action="store_true", help="폴더의 jobs_check.json 지문이 현재 naver_targets.json과 같은지 확인(같으면 0)")
    a = ap.parse_args(argv)
    datetime.date.fromisoformat(a.date)
    T = json.load(open(os.path.join(HERE, "naver_targets.json"), encoding="utf-8"))
    jobs, skipped = jobs_from_targets(T)
    batches = split(jobs)
    mm = mmdd(a.date); D = os.path.join(HERE, "data", "work_" + mm)
    first = sum(len(b) for b in batches[:NFIRST]); second = sum(len(b) for b in batches[NFIRST:])
    print("jobs %d (84 %d + 59 %d); skipped pending %d: %s" % (len(jobs), sum(j["size"] == 84 for j in jobs), sum(j["size"] == 59 for j in jobs), len(skipped), ", ".join("%s %d" % s for s in skipped)))
    for i, b in enumerate(batches, 1):
        print("in_%-2d %s %2d  %s" % (i, "10:00    " if i <= NFIRST else "11:00/13:00", len(b), " ".join("%s:%d" % (j["complex_id"], j["size"]) for j in b)))
    print("10:00 run (in_1..in_%d): %d reads; 11:00/13:00 run (in_%d..in_%d): %d reads" % (NFIRST, first, NFIRST + 1, NBATCH, second))
    if a.check:
        cp = os.path.join(D, "jobs_check.json")
        if not os.path.exists(cp):
            print("CHECK FAIL: %s 없음" % cp); return 3
        saved = json.load(open(cp, encoding="utf-8"))
        cur = fingerprint(T, jobs)
        ok = saved.get("fingerprint") == cur and saved.get("date") == a.date
        fresh = build_check(D, a.date, T, jobs, batches)
        ok = ok and fresh["checks"]["fingerprint_matches_in_files"]
        print("CHECK %s: saved=%s current=%s; in_files match=%s; pass(saved)=%s pass(now)=%s" % ("OK" if ok else "FAIL", saved.get("fingerprint"), cur,
              fresh["checks"]["fingerprint_matches_in_files"], saved.get("pass"), fresh["pass"]))
        if fresh["duplicates"]: print("  duplicates:", fresh["duplicates"])
        if fresh["orphans"]: print("  orphans:", fresh["orphans"])
        return 0 if ok else 3
    if a.dry_run:
        return 0
    os.makedirs(D, exist_ok=True)
    if any(os.path.exists(os.path.join(D, "in_%d.json" % i)) for i in range(1, NBATCH + 1)) and not a.force:
        print("이미 in_*.json이 있음: %s — 덮어쓰려면 --force" % D); return 2
    for i, b in enumerate(batches, 1):
        json.dump(b, open(os.path.join(D, "in_%d.json" % i), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        o = os.path.join(D, "out_%d.json" % i)
        if not os.path.exists(o):
            open(o, "w", encoding="utf-8").write("[]\n")
    open(os.path.join(D, "READ_INSTRUCTIONS.md"), "w", encoding="utf-8").write(instructions(a.date, batches))
    open(os.path.join(D, "merge_%s.py" % mm), "w", encoding="utf-8").write(MERGE.format(date=a.date, mmdd=mm))
    chk = build_check(D, a.date, T, jobs, batches)
    json.dump(chk, open(os.path.join(D, "jobs_check.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("wrote", D, "| jobs_check pass =", chk["pass"], ("| duplicates: %s" % chk["duplicates"]) if chk["duplicates"] else "", ("| orphans: %d" % len(chk["orphans"])) if chk["orphans"] else "")
    return 0

if __name__ == "__main__":
    sys.exit(main())
