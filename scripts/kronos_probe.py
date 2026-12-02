import sys,json
from datetime import date,timedelta
from alphastock.domain import Bar,Series
from alphastock.model_center import ModelCenter
bars=[]
for i in range(100):
    p=10+i*.02+(i%7)*.03
    bars.append(Bar(date(2024,1,1)+timedelta(days=i),p,p*1.01,p*.99,p,10000,amount=p*10000))
s=Series("600519.SH","hfq",bars[-1].day,"synthetic_runtime_fixture",tuple(bars))
# Runtime-only fixture, no investment accuracy claim.
days=[s.as_of+timedelta(days=i) for i in (1,2,3)]
center=ModelCenter(kronos_checkout=sys.argv[1])
try:
    r=center.kronos(s,days,paths=2)
    r2=center.kronos(s,days,paths=2)
    state=center.inspect("kronos")
    assert len(r["paths"])==2 and len(r["distribution"])==3 and len(r2["paths"])==2
    assert state["load_count"]==1 and center.status()["successful_calls"]==2
    print(json.dumps({"revisions":r["revisions"],"path_count":len(r["paths"]),"horizon":len(r["distribution"]),"resident":state},ensure_ascii=False))
finally:center.close()
