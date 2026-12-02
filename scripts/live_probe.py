import sys,json
from datetime import date
from alphastock.data import baostock_series
from alphastock.providers import daily
from alphastock.analysis import report

source=sys.argv[1]
start,end=date(2024,1,2),date(2024,6,28)
s=(daily if source=="akshare" else baostock_series)("600519.SH","hfq",start,end)
assert len(s.bars)>60 and s.bars[-1].day==end, "实际行情覆盖不足"
r=report(s)
assert r["indicators"]["ma60"] is not None
print(json.dumps({"provider":source,"source":s.source,"count":len(s.bars),"first":s.bars[0].day.isoformat(),"last":s.bars[-1].day.isoformat(),"analysis_fields":list(r["indicators"])},ensure_ascii=False))
