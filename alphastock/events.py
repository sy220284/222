"""Dated event impact and industry rotation on explicitly aligned research data."""
from datetime import date,datetime
from math import isfinite
from statistics import mean
from zoneinfo import ZoneInfo

def event_study(series,benchmark,events,windows=(1,5,20)):
    if series.basis!="hfq" or (benchmark.basis!="hfq" and benchmark.asset_type!="index") or series.as_of!=benchmark.as_of:
        raise ValueError("事件研究需同截止日的后复权行情")
    if not windows or any(type(n) is not int or not 1<=n<=60 for n in windows):raise ValueError("事件窗口范围1—60")
    a={b.day:b.close for b in series.bars};b={v.day:v.close for v in benchmark.bars}
    days=list(a)
    if days!=list(b):raise ValueError("事件基准交易日必须完全对齐")
    results=[]
    for event in events:
        ts=datetime.fromisoformat(event["published_at"])
        if ts.tzinfo is None or not event.get("source") or not event.get("title"):raise ValueError("需要带时区的公告时间、来源和标题")
        ts=ts.astimezone(ZoneInfo("Asia/Shanghai"))
        # Conservative daily strategy: no same-day return is attributed to an event.
        indices=[i for i,d in enumerate(days) if d>ts.date()]
        if not indices or indices[0]==0:continue
        i=indices[0];prior=days[i-1]
        metrics={}
        for n in windows:
            j=i+n-1
            if j>=len(days):metrics[str(n)]={"status":"pending"};continue
            end=days[j];r=a[end]/a[prior]-1;br=b[end]/b[prior]-1
            metrics[str(n)]={"status":"evaluated","end":end.isoformat(),"return":r,"benchmark_return":br,"excess":r-br}
        results.append({"title":event["title"],"source":event["source"],"published_at":ts.isoformat(),"first_session":days[i].isoformat(),"windows":metrics})
    return {"symbol":series.ticker,"benchmark":benchmark.ticker,"events":results,"limitations":["事件与收益相关性不等于因果","事件重叠及同时市场新闻未剔除","已知公布时间之后的首个交易日才纳入"]}

def rotation(sectors,as_of,windows=(5,20,60)):
    d=date.fromisoformat(as_of)
    if not sectors or len(sectors)>200 or not windows or any(type(n) is not int or not 1<=n<=250 for n in windows):raise ValueError("板块或窗口参数无效")
    rows=[];aligned=None
    for name,items in sectors.items():
        ds=[date.fromisoformat(x["day"]) for x in items];prices=[float(x["close"]) for x in items]
        if ds!=sorted(set(ds)) or not ds or ds[-1]!=d or any(not isfinite(x) or x<=0 for x in prices):raise ValueError("板块行情必须对齐截止日，不能使用当前成分回填历史")
        if len(prices)<=max(windows):raise ValueError("板块预热样本不足："+name)
        trailing=ds[-max(windows)-1:]
        if aligned is None:aligned=trailing
        elif aligned!=trailing:raise ValueError("板块比较窗口交易日不一致")
        row={"sector":name,**{"r"+str(n):prices[-1]/prices[-n-1]-1 for n in windows}}
        row["rotation_score"]=mean(row["r"+str(n)] for n in windows);rows.append(row)
    rows.sort(key=lambda r:r["rotation_score"],reverse=True)
    return {"as_of":as_of,"rows":rows,"method":"equal-weight multi-window realized sector return","warning":"输入必须为带历史时点的板块指数，不代表未来收益"}
