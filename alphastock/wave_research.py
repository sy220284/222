"""Nested, causal wave evidence and prospective target evaluation."""
from datetime import date
from statistics import mean,median
from .analysis import swings
from .wavegrammar import classify
from .multiscale import structure

def hierarchy(series,thresholds=(.025,.05,.1,.2)):
    if len(thresholds)<2 or list(thresholds)!=sorted(set(thresholds)) or any(not 0<t<1 for t in thresholds):
        raise ValueError("浪级阈值须严格递增")
    levels=[swings(series,t) for t in thresholds]
    result=[]
    for i in range(1,len(levels)):
        coarse,fine=levels[i],levels[i-1]
        # A child's confirmation must be known no later than parent confirmation.
        # Expose boundary mismatches, never manufacture subwaves.
        for a,b in zip(coarse[-16:],coarse[-15:]) if len(coarse)>=16 else zip(coarse,coarse[1:]):
            children=[p for p in fine if a["pivot_date"]<=p["pivot_date"]<=b["pivot_date"] and p["confirmed_at"]<=b["confirmed_at"]]
            exact=bool(children and children[0]["pivot_date"]==a["pivot_date"] and children[-1]["pivot_date"]==b["pivot_date"])
            families=classify(children) if exact else []
            result.append({"coarse_threshold":thresholds[i],"fine_threshold":thresholds[i-1],"start":a,"end":b,
                           "known_at":b["confirmed_at"],"children":children,"boundary_match":exact,
                           "child_families":[{"family":p["family"],"subtype":p["subtype"],"direction":p["direction"]} for p in families],
                           "status":"nested_candidate" if families else "boundary_matched" if exact else "unresolved"})
    return {"levels":[{"threshold":t,"confirmed_pivots":len(p)} for t,p in zip(thresholds,levels)],"segments":result,
            "warning":"层级候选仅使用父浪确认时已知的子浪；边界不吻合及未确认子浪保持未决。"}

def validate_targets(series,threshold=.05,horizon=20,start=None,end=None):
    if series.basis!="hfq" or not 1<=horizon<=120 or not 0<threshold<1:
        raise ValueError("需要后复权及有效预测窗口")
    dates=[b.day for b in series.bars];lookup={d:i for i,d in enumerate(dates)}
    start=start or dates[0];end=end or series.as_of
    if not start<=end<=series.as_of:raise ValueError("验证日期范围无效")
    # Evaluate exactly on a newly confirmed pivot. One candidate of each
    # pattern/direction/count per event, no retrospective pattern selection.
    confirmations=sorted({date.fromisoformat(p["confirmed_at"]) for p in swings(series,threshold) if start<=date.fromisoformat(p["confirmed_at"])<=end})
    events=[]
    for d in confirmations:
        i=lookup[d];prefix=series.prefix(d)
        for c in structure(prefix,threshold):
            if c["known_at"]!=str(d) or c["invalidated"] or not c["target_geometry"]:continue
            lo,hi=c["target_geometry"];reference=prefix.bars[-1].close
            if lo<=0 or lo<=reference<=hi:continue
            row={"known_at":str(d),"pattern":c["pattern"],"completed_pivots":c["completed_pivots"],"direction":c["direction"],
                 "reference":reference,"target":[lo,hi],"invalidation":c["invalidation"],"horizon":horizon}
            if i+horizon>=len(dates) or dates[i+horizon]>end:
                events.append({**row,"status":"pending"});continue
            path=series.bars[i+1:i+horizon+1];invalid=c["invalidation"];sign=1 if c["direction"]=="up" else -1
            # Close-based validation avoids ambiguous intraday touch order.
            hit=next((j for j,b in enumerate(path) if lo<=b.close<=hi),None)
            fail=next((j for j,b in enumerate(path) if invalid is not None and sign*b.close<=sign*invalid),None)
            success=hit is not None and (fail is None or hit<fail)
            distance=min(abs(b.close-max(lo,min(hi,b.close)))/reference for b in path)
            events.append({**row,"status":"evaluated","target_before_invalidation":success,"first_hit_day":str(path[hit].day) if hit is not None else None,
                           "first_invalidation_day":str(path[fail].day) if fail is not None else None,"min_relative_distance":distance,"end":str(path[-1].day)})
    evaluated=[r for r in events if r["status"]=="evaluated"]
    groups={}
    for r in evaluated:groups.setdefault(r["pattern"]+":"+str(r["completed_pivots"]),[]).append(r)
    return {"symbol":series.ticker,"as_of":str(series.as_of),"threshold":threshold,"events":events,
            "statistics":{k:{"count":len(v),"target_before_invalidation_rate":mean(r["target_before_invalidation"] for r in v),
                             "median_relative_distance":median(r["min_relative_distance"] for r in v)} for k,v in groups.items()},
            "warning":"历史确认时点逐一重算，收盘价触及区间才记命中；重叠事件相关，命中率不是未来概率。"}
