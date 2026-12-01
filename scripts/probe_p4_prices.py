from datetime import date
import json
from alphastock.marketdata import _pool_raw
from alphastock.p1data import daily_package,tencent_daily
from alphastock.data import baostock_series
d=date(2026,11,23);t="000593.SZ"
rows,meta=_pool_raw("getTopicZTPool",d)
r=next(r for r in rows if str(r["c"])==t[:6])
print("pool",json.dumps(r,ensure_ascii=False),meta,flush=True)
p=daily_package(d)
print("TDX",next(r for r in p["rows"] if r["symbol"]==t),flush=True)
for provider,fn in (("Tencent",lambda:tencent_daily(t,"raw",d,d)),("BaoStock",lambda:baostock_series(t,"raw",d,d))):
    try:
        s=fn()
        print(provider,[(str(b.day),b.open,b.high,b.low,b.close) for b in s.bars],flush=True)
    except Exception as e:
        print(provider,type(e).__name__,str(e),flush=True)
