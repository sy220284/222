"""Original deterministic indicators, causal swing confirmation and relative strength."""
from statistics import mean, pstdev
from math import sqrt,prod
from bisect import bisect_right
from .domain import Series

def sma(x,n):
    return [None if i+1<n else mean(x[i-n+1:i+1]) for i in range(len(x))]

def ema(x,n):
    out=[None]*len(x); buf=[]; prev=None
    for i,v in enumerate(x):
        if v is None:
            buf=[];prev=None;continue
        if prev is None:
            buf.append(v)
            if len(buf)<n: continue
            prev=mean(buf)
        else:
            prev+=(v-prev)*2/(n+1)
        out[i]=prev
    return out

def rsi(x,n=14):
    out=[None]*len(x)
    if len(x)<=n: return out
    changes=[b-a for a,b in zip(x,x[1:])]
    gain=mean(max(0,v) for v in changes[:n]);loss=mean(max(0,-v) for v in changes[:n])
    for i in range(n,len(x)):
        if i>n:
            v=changes[i-1];gain=(gain*(n-1)+max(0,v))/n;loss=(loss*(n-1)+max(0,-v))/n
        out[i]=50 if gain==loss==0 else (100 if loss==0 else 100-100/(1+gain/loss))
    return out

def atr(bars,n=14):
    tr=[b.high-b.low if i==0 else max(b.high-b.low,abs(b.high-bars[i-1].close),abs(b.low-bars[i-1].close)) for i,b in enumerate(bars)]
    out=[None]*len(tr)
    for i,t in enumerate(tr):
        if i==n-1: out[i]=mean(tr[:n])
        elif i>=n: out[i]=(out[i-1]*(n-1)+t)/n
    return out

def kdj(bars,n=9):
    k=d=50.0
    for i,b in enumerate(bars):
        if i+1<n: continue
        window=bars[i-n+1:i+1];lo=min(v.low for v in window);hi=max(v.high for v in window)
        rsv=100*(b.close-lo)/(hi-lo) if hi>lo else 50
        k=(2*k+rsv)/3;d=(2*d+k)/3
    return {"k":k,"d":d,"j":3*k-2*d} if len(bars)>=n else None

def adx(bars,n=14):
    tr=[];plus=[];minus=[]
    for p,b in zip(bars,bars[1:]):
        tr.append(max(b.high-b.low,abs(b.high-p.close),abs(b.low-p.close)))
        u=b.high-p.high;v=p.low-b.low
        plus.append(u if u>v and u>0 else 0);minus.append(v if v>u and v>0 else 0)
    def wilder(x):
        if len(x)<n: return []
        out=[sum(x[:n])]
        for z in x[n:]: out.append(out[-1]*(n-1)/n+z)
        return out
    t,p,m=map(wilder,(tr,plus,minus))
    if not t: return None
    pos=[100*a/b if b else 0 for a,b in zip(p,t)]
    neg=[100*a/b if b else 0 for a,b in zip(m,t)]
    dx=[100*abs(a-b)/(a+b) if a+b else 0 for a,b in zip(pos,neg)]
    a=wilder(dx)
    return {"plus_di":pos[-1],"minus_di":neg[-1],"adx":a[-1]/n if a else None}

def vwap_proxy(bars,n=20):
    if len(bars)<n: return None
    w=bars[-n:];v=sum(b.volume for b in w)
    return sum((b.high+b.low+b.close)/3*b.volume for b in w)/v if v else None

def indicators(s:Series):
    x=[b.close for b in s.bars]
    a,b=ema(x,12),ema(x,26)
    dif=[u-v if u is not None and v is not None else None for u,v in zip(a,b)]
    dea=ema(dif,9)
    mid=sma(x,20)[-1];sd=pstdev(x[-20:]) if mid is not None else None
    return {"close":x[-1],"ma5":sma(x,5)[-1],"ma10":sma(x,10)[-1],"ma20":mid,
            "ma60":sma(x,60)[-1],"macd_dif":dif[-1],"macd_dea":dea[-1],
            "macd_hist":2*(dif[-1]-dea[-1]) if dea[-1] is not None else None,
            "rsi14":rsi(x)[-1],"atr14":atr(s.bars)[-1],
            "kdj9":kdj(s.bars),"adx14":adx(s.bars),"vwap_typical_proxy20":vwap_proxy(s.bars),
            "boll_upper":mid+2*sd if mid is not None else None,
            "boll_lower":mid-2*sd if mid is not None else None,
            "volume_ratio20":s.bars[-1].volume/mean([b.volume for b in s.bars[-21:-1]]) if len(x)>20 and sum(b.volume for b in s.bars[-21:-1])>0 else None}

def swings(s:Series, threshold=.05):
    if not 0<threshold<1: raise ValueError("波段阈值须在 0—1")
    # Closing prices eliminate uncertain intraday high/low ordering.
    bars=s.bars; low=high=bars[0]; direction=0; result=[]
    def add(p,confirmed,kind):
        result.append({"pivot_date":p.day.isoformat(),"confirmed_at":confirmed.day.isoformat(),"price":p.close,"kind":kind})
    for b in bars[1:]:
        if direction==0:
            if b.close>=low.close*(1+threshold): add(low,b,"low");direction=1;high=b
            elif b.close<=high.close*(1-threshold): add(high,b,"high");direction=-1;low=b
            else:
                if b.close<low.close: low=b
                if b.close>high.close: high=b
        elif direction==1:
            if b.close>high.close: high=b
            elif b.close<=high.close*(1-threshold): add(high,b,"high");direction=-1;low=b
        else:
            if b.close<low.close: low=b
            elif b.close>=low.close*(1+threshold): add(low,b,"low");direction=1;high=b
    return result

def observed_pairs(s:Series):
    """Adjacent observations with no evidenced suspension in the interval."""
    gaps=s.missing_suspended_sessions
    for a,b in zip(s.bars,s.bars[1:]):
        i=bisect_right(gaps,a.day)
        if a.suspended is True or b.suspended is True or (i<len(gaps) and gaps[i]<b.day):continue
        yield a,b

def aligned_returns(s,benchmark,n):
    a={(p.day,b.day):b.close/p.close-1 for p,b in observed_pairs(s)}
    z={(p.day,b.day):b.close/p.close-1 for p,b in observed_pairs(benchmark)}
    keys=sorted(a.keys()&z.keys())[-n:]
    return [(end,a[start,end],z[start,end]) for start,end in keys]

def behavior(s:Series):
    prices=[b.close for b in s.bars]
    ret=[b.close/a.close-1 for a,b in observed_pairs(s)]
    peak=prices[0]; drawdown=0
    for p in prices:
        peak=max(peak,p);drawdown=min(drawdown,p/peak-1)
    return {"samples":len(prices),"return_samples":len(ret),"excluded_suspension_intervals":len(prices)-1-len(ret),"daily_volatility":pstdev(ret) if len(ret)>1 else None,
            "annualized_volatility":pstdev(ret)*sqrt(252) if len(ret)>1 else None,
            "max_drawdown":drawdown if len(prices)>1 else None,"positive_day_ratio":sum(x>0 for x in ret)/len(ret) if ret else None}

def relative(s,benchmark,n=60):
    if n<2 or (s.basis!=benchmark.basis and benchmark.asset_type!="index") or s.as_of!=benchmark.as_of:
        raise ValueError("共振分析需同截止日、同口径，至少两个收益样本")
    rows=aligned_returns(s,benchmark,n)
    if len(rows)<n: return {"samples":len(rows),"correlation":None,"beta":None,"relative_return":None}
    _,x,y=zip(*rows)
    mx,my=mean(x),mean(y)
    cov=mean((u-mx)*(v-my) for u,v in zip(x,y));sx=pstdev(x);sy=pstdev(y)
    return {"samples":n,"benchmark":benchmark.ticker,"benchmark_basis":benchmark.basis,"benchmark_type":benchmark.asset_type,"correlation":cov/(sx*sy) if sx and sy else None,"beta":cov/sy**2 if sy else None,
            "relative_return":prod(1+v for v in x)-prod(1+v for v in y)}

def report(s,benchmark=None):
    return {"symbol":s.ticker,"as_of":s.as_of.isoformat(),"last_bar":s.bars[-1].day.isoformat(),
            "basis":s.basis,"source":s.source,"dataset_version":s.dataset_version,"missing_suspended_sessions":[d.isoformat() for d in s.missing_suspended_sessions],"algorithm_version":"0.1.0",
            "warnings":(["未复权价格跨除权日可能失真"] if s.basis=="raw" else []),
            "indicators":indicators(s),"confirmed_swings":swings(s),"behavior":behavior(s),
            "relative_strength":relative(s,benchmark) if benchmark else None,
            "limitations":["波段识别不是完整艾略特数浪","技术指标不是上涨概率","没有资金/基本面数据时不生成相关判断"]}
