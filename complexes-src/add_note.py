#!/usr/bin/env python3
"""특이사항 수동 기록. 예:

  python3 add_note.py --complex md_7 --size 59 --type url_fix --detail "정렬 토큰을 PRICE_ASC로 고침"
  python3 add_note.py --size all --type data_note --detail "59㎡ 호가를 매일 읽기로 바꿈"
  python3 add_note.py --complex ys_hangaram --name "이촌 한가람" --size 59 --type data_note --detail "..."

type: excluded, abnormal_low, chg_5pct, new_low, url_fix, read_fail, data_note
size: 84, 59, all
"""
import argparse, os, sys
import notes_log as N

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--complex", dest="cid", default="", help="complex_id (예: md_7)")
    ap.add_argument("--name", dest="name", default="", help="단지 이름(생략하면 설정에서 찾음)")
    ap.add_argument("--size", required=True, choices=list(N.SIZES))
    ap.add_argument("--type", dest="typ", required=True, choices=list(N.TYPES))
    ap.add_argument("--detail", required=True)
    ap.add_argument("--date", default="", help="YYYY-MM-DD (기본: 오늘 KST)")
    ap.add_argument("--time", dest="time_kst", default="", help="'YYYY-MM-DD HH:MM KST' (기본: 지금)")
    ap.add_argument("--file", default=None, help="기본: data/notes_log.csv")
    a = ap.parse_args(argv)
    names = N.names_map()
    name = a.name or names.get(a.cid, "")
    if a.cid and not name:
        print("주의: 설정에서 단지 이름을 못 찾았어요. --name으로 넣을 수 있어요.", file=sys.stderr)
    n, row = N.append_manual(a.date, a.time_kst, a.cid, name, a.size, a.typ, a.detail, path=a.file)
    if n:
        print("추가:", row["date"], row["complex_id"] or "(전체)", row["size"], row["type"], row["detail"])
        print("파일:", N.log_path(a.file))
        return 0
    print("이미 같은 기록이 있어 덧붙이지 않았어요:", row["event_key"])
    return 0

if __name__ == "__main__":
    sys.exit(main())
