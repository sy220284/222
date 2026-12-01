# SPDX-License-Identifier: GPL-3.0
"""Python port of go-stock candlePatternsValues and calcChipDistribution.
Upstream ArvinLovegood/go-stock@bafd0f6f7dcffbcd5b5f677c165b9b01e41cd4b8; original reference in go_stock_reference.mjs.
No future bar in a snapshot; historical curve recomputes bins for each prefix.
"""
from math import exp,floor,isfinite
from .domain import finite_number

UPSTREAM="ArvinLovegood/go-stock@bafd0f6f7dcffbcd5b5f677c165b9b01e41cd4b8"

def candle_patterns(bars):
    out=[]
    for i in range(2,len(bars)):
        b=bars[i];o,h,l,c=b.open,b.high,b.low,b.close
        span=h-l
        if span<=0:continue
        body=abs(c-o);upper=h-max(o,c);lower=min(o,c)-l
        a,p=bars[i-2],bars[i-1]
        o1,c1,o2,c2=a.open,a.close,p.open,p.close
        b1,b2=abs(c1-o1),abs(c2-o2)
        name=direction=None
        if c1<o1 and c>o and b2<=b1*.6 and o2<=c1 and c>(o1+c1)/2 and b1>0:name,direction="启明星","bullish"
        elif c1>o1 and c<o and b2<=b1*.6 and o2>=c1 and c<(o1+c1)/2 and b1>0:name,direction="黄昏星","bearish"
        elif i>=3 and c1>o1 and c2>o2 and c>o and c>c2>c1 and o1<o2<c1 and o2<o<c2 and h-c<=max(body,span*.15)*1.5:name,direction="红三兵","bullish"
        elif i>=3 and c1<o1 and c2<o2 and c<o and c<c2<c1 and c1<o2<o1 and c2<o<o2:name,direction="三只乌鸦","bearish"
        elif c2<o2 and c>o and c>=o2 and o<=c2 and body>b2>0:name,direction="看涨吞没","bullish"
        elif c2>o2 and c<o and c<=o2 and o>=c2 and body>b2>0:name,direction="看跌吞没","bearish"
        elif body>0 and lower>=body*2 and upper<=body and i>=5:
            name,direction=("锤头","bullish") if c<bars[i-5].close else ("上吊线","bearish")
        elif body>0 and upper>=body*2 and lower<=body and i>=5:
            name,direction=("倒锤头","bullish") if c<bars[i-5].close else ("流星","bearish")
        if name:out.append({"idx":i,"day":str(b.day),"confirmed_at":str(b.day),"name":name,"direction":direction})
    return out

def _jsround(x,n):
    return floor(x*10**n+.5)/10**n

def distribution(bars,turnover_pct,bins=50):
    if not bars or len(bars)!=len(turnover_pct) or type(bins) is not int or not 5<=bins<=200:raise ValueError("筹码输入长度或分档无效")
    if any(not finite_number(t) or t<0 for t in turnover_pct):raise ValueError("必须提供逐日真实换手率百分数")
    lo=min(b.low for b in bars);hi=max(b.high for b in bars)
    if hi==lo:hi=lo*1.001
    width=(hi-lo)/bins;dist=[0.0]*bins
    for b,turn in zip(bars,turnover_pct):
        rem=1-min(.98,turn/100)
        dist=[v*rem for v in dist]
        vol=b.volume
        if vol<=0:continue
        low,high=b.low,b.high
        center=max(low,min(high,b.amount/vol)) if b.amount is not None and b.amount>0 else (high+low+b.close)/3
        clamp=lambda p:max(0,min(bins-1,floor((p-lo)/width)))
        a,z=clamp(low),clamp(high)
        if high-low<1e-9*max(1,high):
            dist[clamp((low+high)/2)]+=vol;continue
        sigma=max((high-low)*.18,high*1e-6,1e-6)
        weights={i:exp(-.5*((lo+(i+.5)*width-center)/sigma)**2) for i in range(a,z+1) if low<=lo+(i+.5)*width<=high}
        total=sum(weights.values())
        if total<=0:
            for i in range(a,z+1):dist[i]+=vol/(z-a+1)
        else:
            for i,w in weights.items():dist[i]+=vol*w/total
    total=sum(dist);cur=bars[-1].close
    if total<=0:return {"status":"missing_positive_volume","items":[],"avg_cost":None,"profit_ratio":None,"current":cur}
    prices=[lo+(i+.5)*width for i in range(bins)]
    return {"status":"available","items":[{"price":_jsround(p,4),"vol":_jsround(v,4),"ratio":_jsround(v/total,6)} for p,v in zip(prices,dist)],
            "avg_cost":_jsround(sum(p*v for p,v in zip(prices,dist))/total,4),
            "profit_ratio":_jsround(sum(v for p,v in zip(prices,dist) if p<=cur)/total,6),"current":_jsround(cur,4),
            "min_price":lo,"max_price":hi,"turnover_clipped_days":sum(t>98 for t in turnover_pct)}

def history(bars,turnover_pct,bins=50):
    if len(bars)>500:raise ValueError("逐日筹码历史最多500根，避免平方级计算")
    return [{"day":str(b.day),"avg_cost":r["avg_cost"],"profit_ratio":r["profit_ratio"],"status":r["status"]}
            for i,b in enumerate(bars) for r in [distribution(bars[:i+1],turnover_pct[:i+1],bins)]]


def rsi_sma(closes,period=14):
    """Exact go-stock rolling simple-average RSI variant; canonical Wilder RSI remains distinct."""
    out=[None]*len(closes)
    for i in range(period,len(closes)):
        changes=[closes[j]-closes[j-1] for j in range(i-period+1,i+1)]
        gain=sum(max(0,c) for c in changes)/period
        loss=sum(max(0,-c) for c in changes)/period
        out[i]=100 if loss==0 else 100-100/(1+gain/loss)
    return out


def divergence(prices,indicator,dates,pivot_len=5,max_range=60):
    """Direct port of go-stock divergenceValues, explicitly stamp right-window confirmation."""
    if len(prices)!=len(indicator) or len(prices)!=len(dates) or not 1<=pivot_len<=30 or not pivot_len<=max_range<=250:raise ValueError("背离参数无效")
    high=[];low=[]
    for i in range(pivot_len,len(prices)-pivot_len):
        if indicator[i] is None:continue
        others=prices[i-pivot_len:i]+prices[i+1:i+pivot_len+1]
        if all(prices[i]>x for x in others):high.append(i)
        if all(prices[i]<x for x in others):low.append(i)
    out=[]
    for side,points in (("bearish",high),("bullish",low)):
        for a,i in enumerate(points):
            for j in points[a+1:]:
                if j-i>max_range:break
                if (prices[j]>prices[i] and indicator[j]<indicator[i]) if side=="bearish" else (prices[j]<prices[i] and indicator[j]>indicator[i]):
                    out.append({"direction":side,"i1":i,"i2":j,"p1":prices[i],"p2":prices[j],"v1":indicator[i],"v2":indicator[j],"known_at":str(dates[j+pivot_len])})
                    break
    return out
