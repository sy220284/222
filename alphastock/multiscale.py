"""Multi-horizon causal analysis without inventing intraday information."""
from datetime import date
from statistics import median,mean
from .domain import Bar,Series
from .analysis import indicators,swings,relative,behavior
from .waves import candidates

def aggregate(s,period):
    if period not in ("week","month"): raise ValueError("周期无效")
    groups={}
    for b in s.bars:
        key=(b.day.isocalendar().year,b.day.isocalendar().week) if period=="week" else (b.day.year,b.day.month)
        groups.setdefault(key,[]).append(b)
    # Last period may be in progress; retain but label it, never call it completed.
    bars=tuple(Bar(g[-1].day,g[0].open,max(b.high for b in g),min(b.low for b in g),g[-1].close,sum(b.volume for b in g),
                   amount=sum(b.amount for b in g) if all(b.amount is not None for b in g) else None) for g in groups.values())
    return Series(s.ticker,s.basis,s.as_of,s.source+":"+period,bars,s.dataset_version)

def structure(s,threshold):
    p=swings(s,threshold);out=[]
    for n in range(2,min(6,len(p))+1):
        points=p[-n:];sign=1 if points[0]["kind"]=="low" else -1;x=[sign*t["price"] for t in points]
        valid=x[1]>x[0]
        if n>=3: valid=valid and x[0]<x[2]<x[1]
        if n>=4: valid=valid and x[3]>x[1]
        if n>=5: valid=valid and x[1]<x[4]<x[3]
        if n>=6: valid=valid and x[5]>x[3] and x[3]-x[2]>=min(x[1]-x[0],x[5]-x[4])
        if valid:
            current=x[-1];a=x[1]-x[0];targets=[]
            if n==2: targets=[x[1]-.618*a,x[1]-.382*a]
            elif n==3: targets=[x[2]+a,x[2]+1.618*a]
            elif n==4: targets=[x[3]-.382*(x[3]-x[2]),x[3]-.236*(x[3]-x[2])]
            elif n==5: targets=[x[4]+.618*a,x[4]+a]
            elif n==6: targets=[x[5]-.618*(x[5]-x[0]),x[5]-.382*(x[5]-x[0])]
            invalid=x[0] if n<=3 else x[1] if n<=5 else None
            out.append({"pattern":"standard_impulse","completed_pivots":n-1,"next_wave":"ABC" if n==6 else str(n),
                        "direction":"up" if sign==1 else "down","known_at":points[-1]["confirmed_at"],"points":points,
                        "target_geometry":sorted(sign*v for v in targets),"invalidation":sign*invalid if invalid is not None else None,
                        "invalidated":sign*s.bars[-1].close<=invalid if invalid is not None else False})
    # Check zigzag ABC candidates after a confirmed impulse, including incomplete correction.
    for impulse in candidates(s,threshold)[-3:]:
        end=impulse["points"][-1];sign=1 if impulse["direction"]=="up" else -1
        remaining=[t for t in p if t["pivot_date"]>end["pivot_date"]]
        if not 1<=len(remaining)<=3: continue
        x=[sign*end["price"]]+[sign*t["price"] for t in remaining]
        if not x[1]<x[0] or (len(x)>=3 and not x[1]<x[2]<x[0]) or (len(x)==4 and x[3]>=x[1]):continue
        out.append({"pattern":"ABC_zigzag","completed_pivots":len(remaining),"direction":"down" if sign==1 else "up","points":[end]+remaining,
                    "known_at":remaining[-1]["confirmed_at"],"invalidation":end["price"],
                    "invalidated":sign*s.bars[-1].close>=x[0],
                    "target_geometry":sorted([sign*(x[2]-(x[0]-x[1])*v) for v in (.618,1.618)]) if len(x)==3 else []})
    return out

def analyze_scales(s,benchmark=None,sector=None):
    output={}
    for name,series in (("day",s),("week",aggregate(s,"week")),("month",aggregate(s,"month"))):
        stats=indicators(series);thresholds=(.03,.05,.10) if name=="day" else (.05,.10,.20)
        trend="unknown" if stats["ma20"] is None else "up" if stats["close"]>stats["ma20"] else "down" if stats["close"]<stats["ma20"] else "flat"
        from .wavegrammar import analyze as wave_grammar
        output[name]={"grammar":wave_grammar(series,thresholds),"bars":len(series.bars),"trend":trend,"indicators":stats,
                      "wave_degrees":[{"threshold":t,"candidates":structure(series,t)} for t in thresholds],
                      "period_status":"observed_to_cutoff; final period may be incomplete" if name!="day" else "completed_daily_input"}
    links={}
    for k,b in (("market",benchmark),("sector",sector)):
        if b is not None:
            links[k]={str(n):relative(s,b,n) for n in (20,60,120)}
    pivots=swings(s);moves=[b["price"]/a["price"]-1 for a,b in zip(pivots,pivots[1:])]
    up=[x for x in moves if x>0];down=[-x for x in moves if x<0]
    from .wave_research import hierarchy
    return {"hierarchy":hierarchy(s),"scales":output,"resonance":links,"behavior":{**behavior(s),"confirmed_swings":len(moves),
            "median_advance":median(up) if up else None,"median_pullback":median(down) if down else None},
            "limitations":["候选规则非唯一数浪；不覆盖所有三角形、平台形和复杂联合调整","目标仅为斐波那契几何关系","周/月最后周期可能尚未结束"]}
