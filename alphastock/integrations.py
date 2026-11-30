"""Explicit upstream adapters. Import dependencies only when requested."""
from dataclasses import asdict,is_dataclass
from math import isfinite
from datetime import date

def alphasift_screen(strategy="balanced_alpha",limit=20):
    if not 1<=limit<=50: raise ValueError("AlphaSift 数量范围 1—50")
    from alphasift.pipeline import screen
    result=screen(strategy,market="cn",max_output=limit,use_llm=False,explain_filters=True,post_analyzers=["scorecard"])
    return {"source":"AlphaSift","market":"cn","result":asdict(result) if is_dataclass(result) else result}

def kronos_paths(series,future_sessions,predictor,paths=20):
    """User supplies a pinned, loaded KronosPredictor and exchange calendar.
    Each call samples one path. Kronos sample_count>1 averages internally.
    """
    import pandas as pd
    from statistics import median
    if series.basis!="hfq" or len(series.bars)<60 or series.bars[-1].day!=series.as_of:
        raise ValueError("需要至少60根后复权行情，最后交易日与截至日一致")
    if not 2<=paths<=200 or not future_sessions or future_sessions!=sorted(set(future_sessions)) or future_sessions[0]<=series.as_of:
        raise ValueError("预测路径数或真实未来交易日历无效")
    data=series.bars[-min(512,predictor.max_context):]
    if any(b.amount is None for b in data):
        raise ValueError("Kronos 需要真实成交额，不使用估算值")
    frame=pd.DataFrame([{k:getattr(b,k) for k in ("open","high","low","close","volume","amount")} for b in data])
    x=pd.Series(pd.to_datetime([b.day for b in data]));y=pd.Series(pd.to_datetime(future_sessions))
    samples=[]
    for _ in range(paths):
        result=predictor.predict(frame,x,y,len(y),sample_count=1,verbose=False)
        close=list(map(float,result["close"]))
        if len(close)!=len(y) or any(not isfinite(v) or v<=0 for v in close):
            raise ValueError("模型返回无效价格")
        samples.append(close)
    def quantile(xs,p):
        xs=sorted(xs);i=(len(xs)-1)*p;j=int(i);return xs[j]+(i-j)*(xs[min(j+1,len(xs)-1)]-xs[j])
    return {"symbol":series.ticker,"basis":series.basis,"as_of":series.as_of.isoformat(),"source":"Kronos",
            "paths":samples,"distribution":[{"day":d.isoformat(),"p10":quantile(v,.1),"median":median(v),"p90":quantile(v,.9)} for d,v in zip(future_sessions,zip(*samples))],
            "limitations":["未校准的模型样本分位数，不代表真实覆盖概率","权重、交易日历与数据口径需调用者验证"]}

def qlib_predict(dataset,model):
    """Dataset and model must be configured with explicit isolated segments.
    No fit on test data is performed by this adapter.
    """
    return model.predict(dataset,segment="test")
