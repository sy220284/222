"""Recursive degree evidence and prospective targets, with historical split calibration."""
from datetime import date
from statistics import mean,median
from .analysis import swings
from .wavegrammar import classify
from .multiscale import structure

def hierarchy(series,thresholds=(.025,.05,.1,.2)):
    if len(thresholds)<2 or list(thresholds)!=sorted(set(thresholds)) or any(not 0<t<1 for t in thresholds):raise ValueError("浪级阈值须严格递增")
    levels=[swings(series,t) for t in thresholds]
    def segment(a,b,i,known):
        fine=levels[i-1] if i else []
        children=[p for p in fine if a["pivot_date"]<=p["pivot_date"]<=b["pivot_date"] and p["confirmed_at"]<=known]
        exact=bool(children and children[0]["pivot_date"]==a["pivot_date"] and children[-1]["pivot_date"]==b["pivot_date"])
        families=classify(children) if exact else []
        sub=[segment(x,y,i-1,min(known,y["confirmed_at"])) for x,y in zip(children,children[1:])] if exact and i>1 else []
        return {"coarse_threshold":thresholds[i],"fine_threshold":thresholds[i-1] if i else None,"start":a,"end":b,
                "known_at":known,"children":children,"boundary_match":exact,
                "child_families":[{k:p[k] for k in ("family","subtype","direction")} for p in families],
                "subsegments":sub,"status":"nested_candidate" if families else "boundary_matched" if exact else "unresolved"}
    result=[]
    for i in range(1,len(levels)):
        recent=levels[i][-16:]
        result.extend(segment(a,b,i,b["confirmed_at"]) for a,b in zip(recent,recent[1:]))
    return {"levels":[{"threshold":t,"confirmed_pivots":len(p)} for t,p in zip(thresholds,levels)],"segments":result,
            "warning":"递归子浪只读取父浪确认时已经确认的节点；边界和分解不吻合保持未决。"}

def _q(values,p):
    z=sorted(values);i=(len(z)-1)*p;j=int(i)
    return z[j]+(i-j)*(z[min(j+1,len(z)-1)]-z[j])

def validate_targets(series,threshold=.05,horizon=20,start=None,end=None):
    if series.basis!="hfq" or not 1<=horizon<=120 or not 0<threshold<1:raise ValueError("需要后复权及有效预测窗口")
    dates=[b.day for b in series.bars];lookup={d:i for i,d in enumerate(dates)}
    start=start or dates[0];end=end or series.as_of
    if not start<=end<=series.as_of:raise ValueError("验证日期范围无效")
    pivots=swings(series,threshold);confirmations=sorted({date.fromisoformat(p["confirmed_at"]) for p in pivots if start<=date.fromisoformat(p["confirmed_at"])<=end})
    events=[]
    for d in confirmations:
        i=lookup[d];prefix=series.prefix(d)
        for c in structure(prefix,threshold,[p for p in pivots if p["confirmed_at"]<=str(d)]):
            if c["known_at"]!=str(d) or c["target_status"]!="projected":continue
            lo,hi=c["target_geometry"];reference=prefix.bars[-1].close
            row={"known_at":str(d),"pattern":c["pattern"],"completed_pivots":c["completed_pivots"],"direction":c["target_direction"],
                 "reference":reference,"target":[lo,hi],"invalidation":c["invalidation"],"invalidation_side":c["invalidation_side"],"horizon":horizon}
            if i+horizon>=len(dates) or dates[i+horizon]>end:
                events.append({**row,"status":"pending"});continue
            if any(d<x<=dates[i+horizon] for x in series.missing_suspended_sessions) or any(b.suspended is True for b in series.bars[i+1:i+horizon+1]):
                events.append({**row,"status":"excluded_suspension_gap"});continue
            path=series.bars[i+1:i+horizon+1];invalid=c["invalidation"]
            hit=next((j for j,b in enumerate(path) if lo<=b.close<=hi),None)
            fail=next((j for j,b in enumerate(path) if invalid is not None and (b.close<=invalid if c["invalidation_side"]=="below" else b.close>=invalid)),None)
            success=hit is not None and (fail is None or hit<fail)
            distance=min(abs(b.close-max(lo,min(hi,b.close)))/reference for b in path)
            extreme=(max(b.close for b in path) if row["direction"]=="up" else min(b.close for b in path))/reference-1
            events.append({**row,"status":"evaluated","target_before_invalidation":success,"first_hit_day":str(path[hit].day) if hit is not None else None,
                           "first_invalidation_day":str(path[fail].day) if fail is not None else None,"min_relative_distance":distance,
                           "extreme_return":extreme,"end":str(path[-1].day)})
    evaluated=[r for r in events if r["status"]=="evaluated"];groups={}
    for r in evaluated:groups.setdefault(r["pattern"]+":"+str(r["completed_pivots"]),[]).append(r)
    return {"symbol":series.ticker,"as_of":str(series.as_of),"threshold":threshold,"events":events,
            "statistics":{k:{"count":len(v),"target_before_invalidation_rate":mean(r["target_before_invalidation"] for r in v),
                             "median_relative_distance":median(r["min_relative_distance"] for r in v)} for k,v in groups.items()},
            "warning":"逐确认日重算；收盘价触及区间且先于失效才记命中，重叠样本相关。"}

def calibrate(series,threshold=.05,horizon=20,split=None,min_samples=20):
    if type(split) is not date or not series.bars[0].day<split<series.as_of or type(min_samples) is not int or min_samples<5:raise ValueError("需要独立的校准截止日")
    events=validate_targets(series,threshold,horizon)["events"]
    train=[r for r in events if r["status"]=="evaluated" and r["end"]<=str(split)]
    test=[r for r in events if r["status"]=="evaluated" and r["known_at"]>str(split)]
    def key(r):return (r["pattern"],r["completed_pivots"],r["direction"])
    # Exact matching only; one event per key/day. No pooling unrelated patterns or test-set tuning.
    groups={}
    for r in train:groups.setdefault(key(r),[]).append(r)
    bands={k:(_q([r["extreme_return"] for r in v],.1),_q([r["extreme_return"] for r in v],.9),len(v)) for k,v in groups.items() if len(v)>=min_samples}
    # Unconditional same-stock extreme benchmark, using non-overlapping
    # historical blocks ending before the split; independent of the wave count.
    blocks=[];prices=[b.close for b in series.bars];days=[b.day for b in series.bars]
    cutoff=max(i for i,d in enumerate(days) if d<=split)
    for i in range(cutoff-horizon,-1,-horizon):
        if any(days[i]<d<=days[i+horizon] for d in series.missing_suspended_sessions) or any(b.suspended is True for b in series.bars[i+1:i+horizon+1]):continue
        window=prices[i+1:i+horizon+1]
        blocks.append({"up":max(window)/prices[i]-1,"down":min(window)/prices[i]-1})
    baseline={side:(_q([r[side] for r in blocks],.1),_q([r[side] for r in blocks],.9)) for side in ("up","down")} if len(blocks)>=min_samples else {}
    predictions=[]
    for r in test:
        if key(r) not in bands:continue
        lo,hi,n=bands[key(r)];x=r["extreme_return"]
        b=baseline.get(r["direction"])
        predictions.append({"known_at":r["known_at"],"end":r["end"],"key":list(key(r)),"calibration_samples":n,"lower":lo,"upper":hi,
                            "actual":x,"covered":lo<=x<=hi,"absolute_error_to_midpoint":abs(x-(lo+hi)/2),
                            "baseline_covered":b[0]<=x<=b[1] if b else None,"baseline_absolute_error":abs(x-(b[0]+b[1])/2) if b else None})
    # Independent subset: at most one candidate per date, with disjoint outcomes.
    # Fixed lexical selection avoids choosing whichever alternative later performed best.
    independent=[];last_end=""
    for r in sorted(predictions,key=lambda r:(r["known_at"],r["key"])):
        if r["known_at"]>last_end:
            independent.append(r);last_end=r["end"]
    def score(rows):
        comparable=[r for r in rows if r["baseline_covered"] is not None]
        return {"count":len(rows),"coverage":mean(r["covered"] for r in rows) if rows else None,
                "mae_midpoint":mean(r["absolute_error_to_midpoint"] for r in rows) if rows else None,
                "baseline_coverage":mean(r["baseline_covered"] for r in comparable) if comparable else None,
                "baseline_mae_midpoint":mean(r["baseline_absolute_error"] for r in comparable) if comparable else None}
    live=[]
    for c in structure(series,threshold):
        if c["target_status"]!="projected":continue
        k=(c["pattern"],c["completed_pivots"],c["target_direction"])
        if k not in bands:live.append({"key":list(k),"status":"insufficient_calibration","geometry":c["target_geometry"]});continue
        lo,hi,n=bands[k];ref=series.bars[-1].close
        live.append({"key":list(k),"status":"calibrated_historical_range","geometry":c["target_geometry"],"range":[ref*(1+lo),ref*(1+hi)],"samples":n})
    return {"symbol":series.ticker,"split":str(split),"as_of":str(series.as_of),"basis":series.basis,"threshold":threshold,"horizon":horizon,
            "calibration_events":len(train),"test_events":len(test),"tested":len(predictions),"test_coverage":mean(r["covered"] for r in predictions) if predictions else None,
            "test_mae_midpoint":mean(r["absolute_error_to_midpoint"] for r in predictions) if predictions else None,
            "predictions":predictions,"independent_test":score(independent),"baseline_comparison":score(predictions),"baseline_blocks":len(blocks),"current_candidates":live,"warning":"样本不足不生成经验区间；校准截止日固定，测试未参与校准；极值为未来窗口收盘极值，非成交价。"}
