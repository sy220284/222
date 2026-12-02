from datetime import date,timedelta,datetime
from zoneinfo import ZoneInfo
import sys,json
from alphastock.upstream_research import corporate,macro,CORPORATE_TYPES
kind=sys.argv[1]
today=datetime.now(ZoneInfo("Asia/Shanghai")).date()
end=today-timedelta(days=1);start=end-timedelta(days=90)
if kind in CORPORATE_TYPES:r=corporate(kind,"300750.SZ",end-timedelta(days=365),end)
elif kind=="pmi":r=macro(kind,today,today)
elif kind=="social-financing":r=macro(kind,date(2025,1,1),date(2025,12,31))
else:r=macro(kind,start,end)
assert r["rows"],"no real data"
print(json.dumps({"dataset":kind,"rows":len(r["rows"]),"source":r["source_url"],"quality":r["quality"],"revision":r["revision"]},ensure_ascii=False))
