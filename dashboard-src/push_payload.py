#!/usr/bin/env python3
"""UPDATED 뒤 push_files 한 번에 넣을 files 배열을 만든다: publish/push_payload.json (내용을 직접 담음).
커넥터는 호출 1회에 `$file:` 치환을 4개까지만 허용하므로, files 인자 전체를 이 파일 하나로 넘긴다:
  push_files(owner=minibell1, repo=seoul-apartment-dashboard, branch=main, message=<PUBLISH.json message>,
             files="$file:/workspace/seoul-dashboard/publish/push_payload.json")
  ※ 배열 안 항목마다 "$file:..."를 쓰는 방식을 이 파일에 넣으면 치환되지 않고 그 글자 그대로 커밋되니 주의.
기본: 게시 3파일 + dashboard-src/data 백업 3파일. --site-only 이면 게시 3파일만."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); PUB = os.path.join(HERE, "publish")
man = json.load(open(os.path.join(PUB, "PUBLISH.json"), encoding="utf-8"))
files = {f: os.path.join(PUB, f) for f in man["files"]}
if "--site-only" not in sys.argv: files.update(man.get("source_backup", {}))
out = [{"path": p, "content": open(l, encoding="utf-8").read()} for p, l in files.items()]
dst = os.path.join(PUB, "push_payload.json"); json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False)
print(json.dumps({"payload": dst, "message": man["message"], "paths": list(files), "bytes": os.path.getsize(dst)}, ensure_ascii=False))
