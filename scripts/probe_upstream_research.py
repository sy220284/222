from datetime import date,timedelta,datetime
from zoneinfo import ZoneInfo
import sys,json
from alphastock.upstream_research import corporate,ipo_schedule,macro,CORPORATE_TYPES
kind=sys.argv[1]
today=datetime.now(ZoneInfo("Asia/Shanghai")).date()
end=today-timedelta(days=1);start=end-timedelta(days=90)
if kind in CORPORATE_TYPES:
    r=corporate(kind,"300750.SZ",end-timedelta(days=365),end)
    if not r["rows"] and kind in ("earnings-forecast","holder-trades","lockup"):
        # Keep the original empty result, then test a positive control from the
        # same provider and interval; independently re-query the identified stock.
        print(json.dumps({"original_empty":r},ensure_ascii=False),flush=True)
        from alphastock.vendor import a_stock_events as v
        from alphastock.providers import _code
        field="FREE_DATE" if kind=="lockup" else "NOTICE_DATE"
        report={"earnings-forecast":"RPT_PUBLIC_OP_NEWPREDICT","holder-trades":"RPT_SHARE_HOLDER_INCREASE","lockup":"RPT_LIFT_STAGE"}[kind]
        first=end-timedelta(days=365)
        raw=v._em_event_rows(report,f"({field}>='{first}')({field}<='{end}')",field,"-1",10,True,dates={field:(str(first),str(end))})
        assert raw,"positive control source returned no events"
        ticker=_code(raw[0]["SECURITY_CODE"])
        r=corporate(kind,ticker,first,end)
        assert r["rows"],"positive control stock not retrievable"
        print(json.dumps({"positive_control":ticker,"date":raw[0][field]},ensure_ascii=False),flush=True)
elif kind=="ipo-calendar":r=ipo_schedule()
elif kind=="pmi":r=macro(kind,today,today)
elif kind=="social-financing":r=macro(kind,date(2025,1,1),date(2025,12,31))
else:r=macro(kind,start,end)
assert r["rows"],"no real data"
print(json.dumps({"dataset":kind,"rows":len(r["rows"]),"source":r["source_url"],"quality":r["quality"],"revision":r["revision"]},ensure_ascii=False))
