"""Deterministic bounded factor research; no LLM code generation or child agents.
Select on dated cross-sections, report the untouched final segment separately.
"""
from collections import defaultdict
from datetime import date
from statistics import mean
from math import isfinite
from .factors import compute
from .model_tournament import rank_ic
from .universe import membership_map

def expressions():
    out=[]
    for n in (5,10,20,40,60,120):
        out.extend([f"rate(close,{n})",f"close/mean(close,{n})-1",f"std(close,{n})/mean(close,{n})",f"volume/mean(volume,{n})-1",f"(close-min(low,{n}))/(max(high,{n})-min(low,{n})+0.0001)"])
    for a,b in ((5,20),(5,60),(10,40),(20,60),(20,120)):
        out.extend([f"mean(close,{a})/mean(close,{b})-1",f"mean(volume,{a})/mean(volume,{b})-1"])
    return out

def research(universe,train_end,selection_end,test_end,horizon=5,budget=40,snapshots=None,coverage_min=.9,top_k=5):
    # test_end=None is a pre-test discovery operation, with no access to later labels.
    cutoff=selection_end if test_end is None else test_end
    nsegments=2 if test_end is None else 3
    if not train_end<selection_end or (test_end is not None and not selection_end<test_end) or not 1<=horizon<=60 or not 1<=budget<=40 or not 0<coverage_min<=1 or not 1<=top_k<=20:
        raise ValueError("因子研究预算或日期参数无效")
    if len(universe)<3 or len({s.ticker for s in universe})!=len(universe) or any(s.basis!="hfq" or s.asset_type!="stock" or s.as_of<cutoff for s in universe):
        raise ValueError("至少三只证券、后复权与完整研究截止日")
    names={s.ticker for s in universe};members=membership_map(snapshots) if snapshots is not None else None
    # Only evaluate explicitly supplied snapshot dates in historical-pool mode.
    dates={b.day for s in universe for b in s.bars if b.day<=cutoff}
    if members is not None:dates&=set(members)
    results=[];eligible={}
    for s in universe:
        x=s.bars
        for i,b in enumerate(x[:-horizon]):
            if b.day not in dates or i<120:continue
            if members is not None and s.ticker not in members[b.day]:continue
            end=x[i+horizon].day
            if b.suspended is True or b.volume<=0 or any(x[i-120].day<=gap<=end for gap in s.missing_suspended_sessions):continue
            group=0 if end<=train_end else 1 if train_end<b.day and end<=selection_end else 2 if test_end is not None and selection_end<b.day and end<=test_end else None
            if group is not None:eligible[s.ticker,i]=(group,b.day,x[i+horizon].close/b.close-1)
    counts={k:defaultdict(int) for k in range(nsegments)}
    for group,d,_ in eligible.values():counts[group][d]+=1
    # An unavailable stock is not treated as a zero or removed from denominator.
    days=[{d for d,n in counts[k].items() if n>=3 and n/(len(members[d]) if members is not None else len(names))>=coverage_min} for k in range(nsegments)]
    if min(map(len,days))<10:raise ValueError("每个独立研究段均需至少10个覆盖率达标的截面")
    cache={};panels={}
    for expr in expressions()[:budget]:
        rows=[[] for _ in range(nsegments)];values=[[] for _ in range(nsegments)]
        for s in universe:
            vector=compute(s,expr)
            for i,v in enumerate(vector):
                if (s.ticker,i) not in eligible or v is None or not isfinite(v):continue
                group,d,y=eligible[s.ticker,i]
                if d not in days[group]:continue
                rows[group].append({"day":d,"symbol":s.ticker,"y":y});values[group].append(v)
        # Factor-specific missing values must not shrink the cross-section below
        # the requested membership coverage, even if other factors are complete.
        for group in range(nsegments):
            present=defaultdict(int)
            for row in rows[group]:present[row["day"]]+=1
            valid={d for d,n in present.items() if n>=3 and n/(len(members[d]) if members is not None else len(names))>=coverage_min}
            pairs=[(row,v) for row,v in zip(rows[group],values[group],strict=True) if row["day"] in valid]
            rows[group]=[r for r,v in pairs];values[group]=[v for r,v in pairs]
        a=rank_ic(rows[0],values[0])
        if a["mean"] is None or a["dates"]<10:continue
        sign=1 if a["mean"]>=0 else -1
        v=rank_ic(rows[1],[sign*x for x in values[1]])
        if v["mean"] is None or v["dates"]<10:continue
        results.append({"expression":expr,"sign":sign,"train_rank_ic":abs(a["mean"]),"selection_rank_ic":v["mean"],"train_dates":a["dates"],"selection_dates":v["dates"]})
        if test_end is not None:cache[expr]=(rows[2],values[2])
        if members is not None:
            panels[expr]=[{"trade_date":str(r["day"]),"symbol":r["symbol"],"value":sign*x} for r,x in zip(rows[1],values[1],strict=True)]
    if not results:raise ValueError("没有有效因子候选")
    if members is not None:
        from .factor_selection import select_diverse
        selected,diversity=select_diverse(results,panels,top_k)
    else:
        selected=sorted(results,key=lambda r:(-r["selection_rank_ic"],r["expression"]))[:top_k]
        diversity={"status":"not_evaluated","reason":"static_research_universe"}
    final=[]
    for row in selected:
        if test_end is None:
            final.append(row)
        else:
            r,v=cache[row["expression"]];t=rank_ic(r,[row["sign"]*x for x in v])
            final.append({**row,"test_rank_ic":t["mean"],"test_dates":t["dates"]})
    return {"candidate_budget":budget,"candidates":results,"selected":final,"diversity":diversity,
            "coverage":{"mode":"dated_index_membership" if members is not None else "static_research_universe",
                        "min_fraction":coverage_min,"eligible_dates":[len(x) for x in days],"loaded_symbols":len(names)},
            "split":{"train_end":str(train_end),"selection_end":str(selection_end),"test_end":str(test_end) if test_end is not None else None},
            "warning":"选型只使用训练及选择段；静态池含幸存者偏差，截面RankIC不等于扣费后的收益，不自动部署因子"}
