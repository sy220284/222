from datetime import date
import requests,json
from alphastock.p1data import daily_package
from alphastock.marketdata import _pool_raw
from alphastock.vendor.vibe_shortline import _THS_URL,_THS_FIELDS
for d in (date(2026,11,27),date(2026,11,30)):
    r=requests.get(_THS_URL,params={"page":1,"limit":200,"field":_THS_FIELDS,"filter":"HS,GEM2STAR","order_field":"330324","order_type":"0","date":d.strftime("%Y%m%d")},headers={"User-Agent":"Mozilla/5.0"},timeout=15)
    r.raise_for_status()
    data=r.json()["data"]
    print("THS",str(d),"page",data["page"],"rows",len(data["info"]),"sample",json.dumps(data["info"][:2],ensure_ascii=False),flush=True)
    p=daily_package(d);lookup={r["symbol"][:6]:r for r in p["rows"]}
    print("TDX",[(x["code"],lookup.get(x["code"])) for x in data["info"][:2]],flush=True)
    for name in ("getTopicZTPool","getTopicZBPool","getTopicDTPool","getYesterdayZTPool"):
        try:
            rows,meta=_pool_raw(name,d)
            print(name,meta,"sample",json.dumps(rows[:1],ensure_ascii=False),flush=True)
        except Exception as e:print(name,type(e).__name__,str(e),flush=True)
