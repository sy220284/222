"""Independent genuine data probes; no fixture substitutes."""
import sys,json
from datetime import date
from alphastock.p1data import quote,minute_snapshot,tencent_daily,daily_package,baostock_roster,coverage,security_basic,sina_hfq
from alphastock.data import baostock_series
kind=sys.argv[1];d=date(2024,6,28)
if kind=="tencent":
    q=quote(["600519.SH","000001.SH","000001.SZ","920982.BJ"])
    assert len(q["rows"])==4 and all(r["price"]>0 for r in q["rows"])
    s=tencent_daily("600519.SH","raw",date(2024,6,3),d)
    assert len(s.bars)>15
    m=minute_snapshot("600519.SH","m5",20)
    assert len(m["rows"])>0
    print(json.dumps({"quotes":q["rows"],"bars":len(s.bars),"minutes":len(m["rows"])},ensure_ascii=False))
elif kind=="package":
    p=daily_package(d);r=baostock_roster(d);c=coverage(r,p)
    assert p["market_counts"]["BJ"]>50
    assert c["markets"]["SH"]["coverage"]>.8 and c["markets"]["SZ"]["coverage"]>.8
    print(json.dumps({"package_counts":p["market_counts"],"coverage":c},ensure_ascii=False))
elif kind=="delisted":
    r=security_basic("300104.SZ")
    assert r["delist_date"]
    s=baostock_series("300104.SZ","raw",date(2020,6,1),date(2020,7,21))
    assert len(s.bars)>0
    a=sina_hfq(s)
    assert len(a.bars)==len(s.bars)
    print(json.dumps({"security":r,"raw_bars":len(s.bars),"hfq_bars":len(a.bars),"last":str(s.bars[-1].day)},ensure_ascii=False))
else:raise ValueError(kind)
