"""Apply upstream chokepoint classifier to dated, traceable announcement/news titles."""
from hashlib import sha256
from .domain import symbol
from .marketdata import announcements,news
from .vendor.vibe_chokepoint import load_table,scan_chokepoints
def industry_events(ticker,start,as_of,ak=None):
    ticker=symbol(ticker)
    if start>as_of:raise ValueError("日期区间无效")
    items=[];sources=[]
    for name,field,fn in (("announcements","announcement_title",announcements),("news","news_title",news)):
        env=fn(ticker,start,as_of,ak=ak)
        sources.append({"source":env["source"],"rows":len(env["rows"])})
        for r in env["rows"]:
            identity=sha256((name+"|"+ticker+"|"+r["day"]+"|"+r["title"]+"|"+r["url"]).encode()).hexdigest()
            items.append({"id":"ev-"+identity,"script":name,"field":field,"date":r["day"],"value":r["title"],"link":r["url"]})
    if not items:raise ValueError("没有可核验的公告或新闻标题")
    return {"symbol":ticker,"start":str(start),"as_of":str(as_of),"source":"Vibe-Research/chokepoint","revision":"bc2923981ea675d8310e59f2f0f07f1973fac7e9","sources":sources,"evidence":items,**scan_chokepoints(items,load_table()),"warning":"标题分类是待核实线索，保留原链接；不证明实际供应关系、认证通过或订单兑现。新闻仅近期覆盖。"}
