"""Same-calendar, same-basis hypothetical static-weight portfolio analysis."""
from math import sqrt,isfinite
from statistics import mean,pstdev

def risk(series,weights,benchmark=None):
    if not series or set(weights)!=set(series) or any(not isfinite(w) or w<0 for w in weights.values()) or abs(sum(weights.values())-1)>1e-8:
        raise ValueError("仓位权重须非负、合计1，且覆盖全部证券")
    bases={(s.basis,s.as_of) for s in series.values()}
    if len(bases)!=1 or next(iter(bases))[0]=="raw":
        raise ValueError("需要同截止日的复权行情")
    dates=[b.day for b in next(iter(series.values())).bars]
    if len(dates)<3 or any([b.day for b in s.bars]!=dates for s in series.values()):
        raise ValueError("组合必须有至少3根完全对齐的行情，不自动填补缺失")
    prices={k:[b.close for b in s.bars] for k,s in series.items()}
    equity=[sum(weights[k]*p[i]/p[0] for k,p in prices.items()) for i in range(len(dates))]
    returns=[b/a-1 for a,b in zip(equity,equity[1:])]
    peak=equity[0];dd=0
    for value in equity: peak=max(peak,value);dd=min(dd,value/peak-1)
    volatility=pstdev(returns)
    result={"start":dates[0].isoformat(),"end":dates[-1].isoformat(),"total_return":equity[-1]-1,
            "annualized_volatility":volatility*sqrt(252),"max_drawdown":dd,
            "sharpe_zero_rf":mean(returns)/volatility*sqrt(252) if volatility else None,
            "contributions":{k:weights[k]*(p[-1]/p[0]-1) for k,p in prices.items()},
            "equity":[{"day":d.isoformat(),"value":v} for d,v in zip(dates,equity)],
            "method":"initial weights buy-and-hold, adjusted total value; no rebalancing, fees or cash"}
    if benchmark:
        if [b.day for b in benchmark.bars]!=dates or benchmark.as_of!=next(iter(bases))[1] or (benchmark.asset_type!="index" and (benchmark.basis,benchmark.as_of) not in bases):
            raise ValueError("基准日期/口径不一致")
        br=benchmark.bars[-1].close/benchmark.bars[0].close-1
        result["benchmark_basis"]=benchmark.basis;result["benchmark_type"]=benchmark.asset_type;result["benchmark_return"]=br;result["excess_return"]=result["total_return"]-br
    return result
