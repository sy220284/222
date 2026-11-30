import sys,json
from datetime import date,timedelta
from alphastock.domain import Bar,Series
from alphastock.model_runtime import kronos
bars=[]
for i in range(100):
    p=10+i*.02+(i%7)*.03
    bars.append(Bar(date(2024,1,1)+timedelta(days=i),p,p*1.01,p*.99,p,10000,amount=p*10000))
s=Series("600519.SH","hfq",bars[-1].day,"synthetic_runtime_fixture",tuple(bars))
# Runtime-only fixture, no investment accuracy claim.
days=[s.as_of+timedelta(days=i) for i in (1,2,3)]
r=kronos(s,days,sys.argv[1],paths=2)
assert len(r["paths"])==2 and len(r["distribution"])==3
print(json.dumps({"revisions":r["revisions"],"path_count":len(r["paths"]),"horizon":len(r["distribution"])},ensure_ascii=False))
