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
                   suspended=True if all(b.suspended is True for b in g) else False if all(b.suspended is False for b in g) else None,
                   amount=sum(b.amount for b in g) if all(b.amount is not None for b in g) else None) for g in groups.values())
    return Series(s.ticker,s.basis,s.as_of,s.source+":"+period,bars,s.dataset_version,s.missing_suspended_sessions,asset_type=s.asset_type)

def structure(s,threshold,pivots=None):
    p=swings(s,threshold) if pivots is None else pivots;out=[]
    def append(pattern,points,sign,targets,invalid,side,next_wave):
        if not targets:return
        target=sorted(sign*v for v in targets)
        invalid=sign*invalid if invalid is not None else None
        # side is stated in actual price space; never use projected direction as rule.
        side=("below" if sign==1 else "above") if side=="origin" else ("above" if sign==1 else "below")
        known=points[-1]["confirmed_at"];pivot=points[-1]["pivot_date"]
        path=[b for b in s.bars if str(b.day)>pivot and b.suspended is not True]
        breach=next((str(b.day) for b in path if invalid is not None and (b.close<=invalid if side=="below" else b.close>=invalid)),None)
        reference=s.bars[-1].close
        anchor=points[-1]["price"]
        direction="up" if target[0]>anchor else "down" if target[1]<anchor else "inside"
        reached=any(target[0]<=b.close<=target[1] for b in path)
        crossed=any(b.close>target[1] if direction=="up" else b.close<target[0] if direction=="down" else True for b in path)
        # A target already crossed since the anchor is historical, not a fresh forecast.
        status="invalidated" if breach else "already_reached_or_crossed" if reached or crossed or direction=="inside" else "projected" if target[0]>0 else "invalid_geometry"
        out.append({"pattern":pattern,"completed_pivots":len(points)-1,"next_wave":next_wave,
                    "direction":"up" if sign==1 else "down","target_direction":direction,"known_at":known,"points":points,
                    "target_geometry":target,"invalidation":invalid,"invalidation_side":side,"invalidated":breach is not None,
                    "first_invalidation_day":breach,"target_status":status})
    for n in range(2,min(6,len(p))+1):
        points=p[-n:];sign=1 if points[0]["kind"]=="low" else -1;x=[sign*t["price"] for t in points]
        valid=x[1]>x[0]
        if n>=3:valid=valid and x[0]<x[2]<x[1]
        if n>=4:valid=valid and x[3]>x[1]
        if n>=5:valid=valid and x[1]<x[4]<x[3]
        if n>=6:valid=valid and x[5]>x[3] and x[3]-x[2]>=min(x[1]-x[0],x[5]-x[4])
        if not valid:continue
        a=x[1]-x[0]
        if n==2:targets=[x[1]-.618*a,x[1]-.382*a];invalid=x[0];side="origin"
        elif n==3:targets=[max(x[1],x[2]+a),max(x[1],x[2]+1.618*a)];invalid=x[2];side="origin"
        elif n==4:targets=[max(x[1],x[3]-.382*(x[3]-x[2])),max(x[1],x[3]-.236*(x[3]-x[2]))];invalid=x[1];side="origin"
        elif n==5:targets=[max(x[3],x[4]+.618*a),max(x[3],x[4]+a)];invalid=x[4];side="origin"
        else:targets=[x[5]-.618*(x[5]-x[0]),x[5]-.382*(x[5]-x[0])];invalid=x[5];side="extreme"
        append("standard_impulse",points,sign,targets,invalid,side,"ABC" if n==6 else str(n))
    from .wavegrammar import classify
    # Complete candidates at the latest confirmed pivot; keep alternatives.
    for n in (4,6,8,12):
        if len(p)<n:continue
        part=p[-n:]
        for c in classify(part):
            if c["family"]=="impulse" and c["subtype"]=="standard":continue
            if c["family"]=="triangle":
                # Triangles need preceding trend context, which geometry alone cannot establish.
                out.append({**c,"pattern":"triangle:"+c["subtype"],"completed_pivots":n-1,"next_wave":"context_required",
                            "target_geometry":[],"target_status":"context_required","invalidated":False,"invalidation":None,"invalidation_side":None})
                continue
            sign=1 if c["direction"]=="up" else -1;x=[sign*t["price"] for t in part];span=abs(x[-1]-x[0])
            if span>0:append(c["family"]+":"+c["subtype"],part,sign,[x[-1]-.618*span,x[-1]-.382*span],x[-1],"extreme","reversal_candidate")
    # Incomplete ABC after a standard impulse. Its target is a continuation of A, not the original impulse.
    for impulse in candidates(s,threshold)[-3:]:
        end=impulse["points"][-1];sign=-1 if impulse["direction"]=="up" else 1
        remaining=[t for t in p if t["pivot_date"]>end["pivot_date"]]
        if len(remaining)!=2:continue
        x=[sign*end["price"]]+[sign*t["price"] for t in remaining]
        if x[0]<x[2]<x[1]:
            append("ABC_zigzag",[end]+remaining,sign,[x[2]+.618*(x[1]-x[0]),x[2]+1.618*(x[1]-x[0])],x[2],"origin","C")
    return out

def analyze_scales(s,benchmark=None,sector=None):
    from .wavegrammar import analyze as wave_grammar
    from .wave_research import hierarchy
    from .stock_profile import profile,resonance
    output={}
    for name,series in (("day",s),("week",aggregate(s,"week")),("month",aggregate(s,"month"))):
        stats=indicators(series);thresholds=(.03,.05,.10) if name=="day" else (.05,.10,.20)
        trend="unknown" if stats["ma20"] is None else "up" if stats["close"]>stats["ma20"] else "down" if stats["close"]<stats["ma20"] else "flat"
        # Only periods with a subsequent observed period are certainly closed without a separate calendar.
        confirmed=series if name=="day" else Series(series.ticker,series.basis,series.as_of,series.source,series.bars[:-1],series.dataset_version,asset_type=series.asset_type) if len(series.bars)>1 else None
        grammar=wave_grammar(confirmed,thresholds) if confirmed else None
        waves=[{"threshold":t,"candidates":structure(confirmed,t)} for t in thresholds] if confirmed else []
        # Every nested confirmation becomes observable on the first observed
        # session of the next period, including grammar pivots and child waves.
        if name!="day":
            key=lambda d:(d.isocalendar().year,d.isocalendar().week) if name=="week" else (d.year,d.month)
            first={}
            for bar in s.bars:first.setdefault(key(bar.day),bar.day.isoformat())
            reveal={str(prev.day):first[key(cur.day)] for prev,cur in zip(series.bars,series.bars[1:])}
            def redate(value):
                if isinstance(value,list):return [redate(x) for x in value]
                if not isinstance(value,dict):return value
                result={k:redate(v) for k,v in value.items()}
                for field in ("known_at","confirmed_at"):
                    if field in value and value[field] is not None:
                        if value[field] not in reveal:raise ValueError("周期确认缺少后续交易观察")
                        result["period_"+field]=value[field]
                        result[field]=reveal[value[field]]
                if "period_known_at" in result:result["period_confirmation_date"]=result["period_known_at"]
                return result
            waves=redate(waves)
            grammar=redate(grammar)
        output[name]={"grammar":grammar,"bars":len(series.bars),"trend":trend,"indicators":stats,
                      "wave_degrees":waves,"confirmed_periods":len(confirmed.bars) if confirmed else 0,
                      "period_status":"last period excluded from confirmed waves; indicators provisional" if name!="day" else "completed_daily_input"}
    links={}
    for k,b in (("market",benchmark),("sector",sector)):
        if b is not None:links[k]={str(n):relative(s,b,n) for n in (20,60,120)}
    return {"hierarchy":hierarchy(s),"scales":output,"resonance":links,"resonance_detail":resonance(s,benchmark,sector),
            "behavior":profile(s,benchmark,sector),
            "limitations":["浪型保留几何候选与未决子浪；三角形和复杂组合必须结合所在浪级","目标是待验证区间，历史命中率非未来概率","周/月最后周期指标仅为暂态，未参与确认"]}
