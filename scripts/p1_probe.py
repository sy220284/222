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
    print(json.dumps({"quotes":q["rows"],"bars":len(s.bars)},ensure_ascii=False))
    m=minute_snapshot("600519.SH","m5",20)
    assert len(m["rows"])>0
    print(json.dumps({"minutes":len(m["rows"]),"pending":m["pending_interval_ends"]},ensure_ascii=False))
elif kind=="package":
    p=daily_package(d);r=baostock_roster(d);c=coverage(r,p)
    assert p["market_counts"]["BJ"]>50
    assert c["markets"]["SH"]["coverage"]>.8 and c["markets"]["SZ"]["coverage"]>.8
    from alphastock.p1data import package_series
    bj=next(row["symbol"] for row in p["rows"] if row["symbol"].endswith(".BJ") and row["status"]=="priced" and row["volume_shares"]>0)
    series,report=package_series(bj,d,d,[d],lambda day:p)
    assert len(series.bars)==1 and report["coverage"]==1
    print(json.dumps({"package_counts":p["market_counts"],"coverage":c,"bj_sample":bj,"bj_close":series.bars[0].close},ensure_ascii=False))
elif kind=="delisted":
    r=security_basic("300104.SZ")
    assert r["delist_date"]
    s=baostock_series("300104.SZ","raw",date(2020,6,1),date(2020,7,21))
    assert len(s.bars)>0
    a=sina_hfq(s)
    assert len(a.bars)==len(s.bars)
    assert r["list_date"]<r["delist_date"] and str(s.bars[-1].day)<=r["delist_date"]
    print(json.dumps({"security":r,"raw_bars":len(s.bars),"hfq_bars":len(a.bars),"last":str(s.bars[-1].day)},ensure_ascii=False))
else:raise ValueError(kind)
