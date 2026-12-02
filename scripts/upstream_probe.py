"""Real integrations; report failures explicitly. No mock fallback."""
import sys,json,os,time
from datetime import date
from urllib.error import URLError

kind=sys.argv[1]
if kind=="vibe":
    from alphastock.vibe import query
    value=query("get_market_data",{"codes":["600519.SH"],"start_date":"2024-01-02","end_date":"2024-01-31","source":"baostock","interval":"1D","max_rows":0})
    result=value["result"]
    print(json.dumps(result,ensure_ascii=False)[:12000])
    def has_bars(v):
        if isinstance(v,dict):
            if {"open","high","low","close"}<=v.keys():return True
            return any(has_bars(x) for x in v.values())
        if isinstance(v,list):return any(has_bars(x) for x in v)
        if isinstance(v,str):
            try:return has_bars(json.loads(v))
            except (ValueError,TypeError):return False
        return False
    assert has_bars(result),"Vibe未返回真实OHLC数据"
elif kind=="alphasift":
    from alphastock.integrations import alphasift_screen
    r=alphasift_screen(limit=3)
    print(json.dumps(r,ensure_ascii=False,default=str)[:12000])
    assert r["result"],"AlphaSift未返回研究结果"
elif kind=="cnequity":
    from alphastock.data import CNEquity
    c=CNEquity("http://127.0.0.1:8788/mcp",os.environ["CNE_TOKEN"])
    for i in range(30):
        try:
            description=c.call("describe_lake",{});break
        except URLError:
            if i==29:raise
            time.sleep(1)
    print(json.dumps(description,ensure_ascii=False)[:4000])
    p=c.call("query_bars",{"dataset":"daily_bars","limit":10,"include_provenance":True})
    assert p["rows"],"演示湖缺失真实行情"
    print(json.dumps(p,ensure_ascii=False)[:5000])
    row=dict(zip(p["columns"],p["rows"][0],strict=True))
    d=date.fromisoformat(row["trade_date"]);s=c.bars(row["symbol"],"raw",d,d)
    assert s.bars and s.bars[0].day==d
    from alphastock.data import baostock_series
    end=date(2024,1,31)
    original=baostock_series("600519.SH","raw",date(2024,1,2),end)
    lake=c.bars(original.ticker,"raw",date(2024,1,2),end)
    assert [(b.day,b.close,b.volume) for b in original.bars]==[(b.day,b.close,b.volume) for b in lake.bars], "实际源数据与原生湖查询不一致"
    print("CNEquity real adapter: "+s.ticker+" "+str(d))
    first=c.fundamentals("000001.SZ",date(2024,6,30),["revenue"])
    revised=c.fundamentals("000001.SZ",date(2025,6,30),["revenue"])
    assert [r["item_value"] for r in first["rows"]]==[100.0]
    assert [r["item_value"] for r in revised["rows"]]==[90.0]
    assert all(r["pit_is_exact"] for r in first["rows"]+revised["rows"])
    print("CNEquity native strict PIT boundary fixture passed: 100 before revision; 90 after revision")
else:raise ValueError(kind)
