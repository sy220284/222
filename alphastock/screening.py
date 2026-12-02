"""Transparent price-only local ranking. No LLM or missing factor imputation."""
from .analysis import indicators,behavior

def screen(series,limit=20,conditions=None):
    if not series or not 1<=limit<=1000: raise ValueError("股票池或数量无效")
    if len({s.ticker for s in series})!=len(series) or len({(s.as_of,s.basis) for s in series})!=1:
        raise ValueError("股票池需同日期同复权口径、无重复")
    if series[0].basis=="raw": raise ValueError("筛选须使用复权行情")
    selected=None
    if conditions is not None:
        from .daily_signals import evaluate
        evaluated=evaluate(series,conditions)
        selected={r['symbol'] for r in evaluated['rows'] if r['day']==series[0].as_of.isoformat() and r['matched']}
    rows=[];excluded=[]
    for s in series:
        if len(s.bars)<61 or s.bars[-1].day!=s.as_of:
            excluded.append({"symbol":s.ticker,"reason":"INSUFFICIENT_OR_STALE_BARS"});continue
        recent=s.bars[-61:]
        if any(b.suspended is True for b in recent) or any(recent[0].day<d<=recent[-1].day for d in s.missing_suspended_sessions):
            excluded.append({"symbol":s.ticker,"reason":"SUSPENSION_IN_MOMENTUM_WINDOW"});continue
        stability=behavior(s)["daily_volatility"]
        if stability is None:
            excluded.append({"symbol":s.ticker,"reason":"INSUFFICIENT_RETURN_SAMPLES"});continue
        if selected is not None and s.ticker not in selected:
            excluded.append({"symbol":s.ticker,"reason":"CUSTOM_CONDITIONS_NOT_CONFIRMED"});continue
        p=[b.close for b in s.bars]
        rows.append({"symbol":s.ticker,"momentum20":p[-1]/p[-21]-1,"momentum60":p[-1]/p[-61]-1,
                     "stability":-stability,"source":s.source})
    # Cross-sectional percentile with midrank for tied values.
    for key in ("momentum20","momentum60","stability"):
        values=sorted(r[key] for r in rows);n=len(values)
        for r in rows:
            rank=(sum(v<r[key] for v in values)+.5*sum(v==r[key] for v in values))/n
            r[key+"_rank"]=rank
    for r in rows:
        r["score"]=100*(.4*r["momentum20_rank"]+.35*r["momentum60_rank"]+.25*r["stability_rank"])
    return {"as_of":series[0].as_of.isoformat(),"picks":sorted(rows,key=lambda r:(-r["score"],r["symbol"]))[:limit],
            "eligible":len(rows),"excluded":excluded,**({"conditions":conditions,"condition_algorithm":evaluated["algorithm"]} if selected is not None else {}),"weights":{"momentum20":.4,"momentum60":.35,"stability":.25},
            "limitations":["仅价格和波动率因子；未包含基本面/资金/未知停牌排雷；已知近60收益区间停牌剔除","评分非上涨概率"]}
