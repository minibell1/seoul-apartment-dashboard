# R-ONE 통계표 화면(IBSheet) 머리행 구조를 그대로 따른 시험용 CSV 생성 (값은 R-ONE 원자료에서 가져옴)
import json, csv, io
w=json.load(open("raw/weekly_raw.json",encoding="utf-8")); m=json.load(open("raw/monthly_raw.json",encoding="utf-8"))
per=sorted(w["dates"])
def cates(c):
    c=[x for x in c]; 
    while len(c)<4: c.append(c[-1])
    return c[:4]
def weekly(periods, scale=1.0, dp=2, keys=None):
    out=io.StringIO(); wr=csv.writer(out)
    dts=[w["dates"][p] for p in periods]
    wr.writerow(["No","지역","지역","지역","지역"]+[d for d in dts for _ in (0,1)])
    wr.writerow(["No","지역","지역","지역","지역"]+["지수"]*(2*len(dts)))
    wr.writerow(["No","지역","지역","지역","지역"]+["원자료","전기대비증감률"]*len(dts))
    for n,(k,r) in enumerate(w["regions"].items(),1):
        if keys and k not in keys: continue
        row=[n]+cates(r["cate"])
        for p in periods:
            od=r["od"].get(p); pr=r["pr"].get(p)
            row += ["" if od in (None,"") else f"{float(od)*scale:.{dp}f}", "" if pr in (None,"") else pr]
        wr.writerow(row)
    return out.getvalue()
open("tests/csv/weekly_full_cp949.csv","wb").write(weekly(per,dp=2).encode("cp949"))
open("tests/csv/weekly_last3_utf8bom.csv","wb").write(("\ufeff"+weekly(per[-3:])).encode("utf-8"))
open("tests/csv/weekly_rebased_partial.csv","wb").write(weekly(per[-3:],scale=1.07).encode("utf-8"))
open("tests/csv/garbage.csv","wb").write("이름,나이\n홍길동,30\n".encode("cp949"))
mp=sorted(m["dates"])
out=io.StringIO(); wr=csv.writer(out)
wr.writerow(["No","지역","지역","지역","지역"]+[m["dates"][p] for p in mp[-3:]])
wr.writerow(["No","지역","지역","지역","지역"]+["가격"]*3)
for n,(k,r) in enumerate(m["regions"].items(),1):
    wr.writerow([n]+cates(r["cate"])+[("" if r["od"].get(p) is None else r["od"][p]) for p in mp[-3:]])
open("tests/csv/monthly_last3_cp949.csv","wb").write(out.getvalue().encode("cp949"))
print("ok")
