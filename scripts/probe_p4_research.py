from datetime import date,datetime,timedelta
from zoneinfo import ZoneInfo
import json,sys
from alphastock.financials import financials,sina_flow
from alphastock.industry_chain import segment_graph
from alphastock.providers import calendar,flows
from alphastock.marketdata import announcements,news,dragon_tiger
from alphastock.events import rotation,event_study
from alphastock.benchmarks import tencent_sector_index,baostock_index
from alphastock.data import baostock_series
area=sys.argv[1]
today=datetime.now(ZoneInfo("Asia/Shanghai")).date()
days=calendar(today-timedelta(days=30),today-timedelta(days=1));end=days[-1]
def emit(x):print(json.dumps(x,ensure_ascii=False,allow_nan=False),flush=True)
if area=="financial":
    r=financials("600519.SH",date(2025,12,31),2)
    assert all(v>0 for v in r["coverage"].values())
    assert all(x["published_date"]<=r["as_of"] for x in r["rows"])
    emit({"financial_coverage":r["coverage"],"quality":r["quality"]})
elif area=="industry":
    r=segment_graph("600519.SH",date(2025,12,31))
    assert r["edges"] and all(e["published_date"]<=r["as_of"] and e["filing_url"] for e in r["edges"])
    emit({"nodes":len(r["nodes"]),"edges":len(r["edges"]),"period":r["period_end"],"sample":r["edges"][0]})
elif area=="sina-flow":
    r=sina_flow("600519.SH",days[-5],end);assert len(r["rows"])>=4
    emit({"source":r["source"],"count":len(r["rows"]),"sample":r["rows"][0]})
elif area=="flows":
    r=flows("600519.SH",days[-5],end);assert len(r["rows"])>=4
    emit({"coverage":r["coverage"],"count":len(r["rows"])})
elif area=="announcements":
    a=announcements("600519.SH",date(2025,4,1),date(2025,5,31));assert a["rows"]
    s=baostock_series("600519.SH","hfq",date(2025,3,1),date(2025,7,31))
    b=baostock_index("000001.SH",date(2025,3,1),date(2025,7,31))
    ev=[{"published_at":r["day"]+"T23:59:59+08:00","source":r["url"],"title":r["title"]} for r in a["rows"] if r["url"]]
    x=event_study(s,b,ev);assert x["events"]
    emit({"announcements":len(a["rows"]),"event_study":len(x["events"]),"sample":x["events"][0]})
elif area=="news":
    r=news("600519.SH",end-timedelta(days=30),end);assert r["rows"]
    emit({"count":len(r["rows"]),"first":r["rows"][0]["title"]})
elif area=="dragon-tiger":
    r=dragon_tiger("300750.SZ",date(2020,1,1),date(2020,3,31));assert r["rows"]
    emit({"count":len(r["rows"]),"sample":r["rows"][0]})
elif area=="historical-industry":
    from alphastock.vendor.sw_industry import sw_industry_history
    from alphastock.industry_chain import historical_industry
    frame=sw_industry_history()
    rows=[historical_industry("000001.SZ",date(y,1,1),frame) for y in (2013,2016,2026)]
    assert all(r["status"]=="available" and r["classification"]["since"]<=r["as_of"] for r in rows)
    assert len({r["classification"]["industry_code"] for r in rows})>=2
    emit({"history_rows":len(frame),"sample":rows})
elif area=="rotation":
    start=date(2025,1,2);end=date(2025,12,31)
    ss=[tencent_sector_index(t,start,end) for t in ("000932.SH","000933.SH","000934.SH")]
    r=rotation({s.ticker:[{"day":str(b.day),"close":b.close} for b in s.bars] for s in ss},str(end));assert len(r["rows"])==3
    emit(r)
else:raise ValueError(area)
