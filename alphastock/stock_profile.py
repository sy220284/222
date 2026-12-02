"""Stock-specific behavior and aligned market/sector resonance."""
from statistics import mean,median,pstdev
from .analysis import behavior,swings,atr,observed_pairs,aligned_returns
from .multiscale import aggregate
from math import sqrt

def _stats(x):
    return {"count":len(x),"median":median(x) if x else None,"mean":mean(x) if x else None}

def _pair(s,b,n,aligned=None):
    if s.as_of!=b.as_of:raise ValueError("共振截至日不一致")
    if s.basis!=b.basis and b.asset_type!="index":raise ValueError("共振复权口径不一致")
    aligned=aligned_returns(s,b,n) if aligned is None else aligned
    days=[d for d,_,_ in aligned]
    rows=[(x,y) for _,x,y in aligned]
    def beta(p):
        if len(p)<5:return None
        x,y=zip(*p);mx,my=mean(x),mean(y);sy=pstdev(y)
        return mean((v-mx)*(w-my) for v,w in p)/sy**2 if sy else None
    if not rows:return {"samples":0,"correlation":None,"up_beta":None,"down_beta":None,"same_direction_fraction":None,"relative_return":None}
    x,y=zip(*rows);sx,sy=pstdev(x),pstdev(y);mx,my=mean(x),mean(y)
    from math import prod
    return {"samples":len(rows),"correlation":mean((v-mx)*(w-my) for v,w in rows)/(sx*sy) if sx and sy else None,
            "beta":beta(rows),"up_beta":beta([r for r in rows if r[1]>0]),"down_beta":beta([r for r in rows if r[1]<0]),
            "same_direction_fraction":mean((v>0 and w>0) or (v<0 and w<0) or (v==w==0) for v,w in rows),
            "relative_return":prod(1+v for v in x)/prod(1+w for w in y)-1,"end":str(days[-1])}

def resonance(s,benchmark=None,sector=None):
    result={}
    for name,b in (("market",benchmark),("sector",sector)):
        if b is None:result[name]={"status":"not_supplied"};continue
        frames={}
        for period,stock,base,n in (("day",s,b,60),("week",aggregate(s,"week"),aggregate(b,"week"),26),("month",aggregate(s,"month"),aggregate(b,"month"),12)):
            # Match period end dates, and remove final unfinished period.
            if period!="day":
                from dataclasses import replace
                if min(len(stock.bars),len(base.bars))<3:frames[period]={"samples":0,"status":"insufficient"};continue
                stock=replace(stock,bars=stock.bars[:-1]);base=replace(base,bars=base.bars[:-1])
                # Keep every known suspended session, even when it lies inside
                # a weekly/monthly bucket rather than on its endpoint.
                from bisect import bisect_right
                def returns(daily,aggregated):
                    blocked=sorted(set(daily.missing_suspended_sessions)|{bar.day for bar in daily.bars if bar.suspended is True})
                    result={}
                    for x,y in observed_pairs(aggregated):
                        i=bisect_right(blocked,x.day)
                        if i<len(blocked) and blocked[i]<=y.day:continue
                        result[x.day,y.day]=y.close/x.close-1
                    return result
                x,y=returns(s,stock),returns(b,base)
                keys=sorted(x.keys()&y.keys())[-n:]
                frames[period]=_pair(stock,base,n,[(end,x[start,end],y[start,end]) for start,end in keys])
                frames[period]["excluded_known_suspension"]=True
            else:frames[period]=_pair(stock,base,n)
        result[name]={"status":"available","symbol":b.ticker,"source":b.source,"periods":frames}
    return result

def profile(s,benchmark=None,sector=None):
    b=s.bars;pivots=swings(s);lookup={str(v.day):i for i,v in enumerate(b)}
    legs=[]
    for a,z in zip(pivots,pivots[1:]):
        i,j=lookup[a["pivot_date"]],lookup[z["pivot_date"]]
        legs.append({"return":z["price"]/a["price"]-1,"bars":j-i,"volume_shares":sum(v.volume for v in b[i+1:j+1]),
                     "known_at":z["confirmed_at"],"direction":"up" if z["kind"]=="high" else "down"})
    up=[v for v in legs if v["return"]>0];down=[v for v in legs if v["return"]<0]
    # Breakout outcomes are evaluated only after ten subsequent observed sessions.
    events=[];excluded=0
    valid={(u.day,v.day) for u,v in observed_pairs(s)}
    for i in range(20,len(b)-10):
        if b[i].close>max(v.high for v in b[i-20:i]):
            if any((b[j-1].day,b[j].day) not in valid for j in range(i-19,i+11)):
                excluded+=1;continue
            events.append(b[i+10].close/b[i].close-1)
    v=atr(b)[-1]
    return {**behavior(s),"confirmed_swings":len(legs),"median_advance":median([v["return"] for v in up]) if up else None,
            "median_pullback":median([-v["return"] for v in down]) if down else None,
            "advance_duration":_stats([v["bars"] for v in up]),"pullback_duration":_stats([v["bars"] for v in down]),
            "advance_volume":_stats([v["volume_shares"] for v in up]),"pullback_volume":_stats([v["volume_shares"] for v in down]),
            "atr14_fraction":v/b[-1].close if v is not None else None,
            "intraday_amplitude":_stats([(v.high-v.low)/v.open for v in b]),
            "overnight_gap":_stats([abs(v.open/u.close-1) for u,v in observed_pairs(s)]),
            "breakout_10bar":{"count":len(events),"excluded_suspension_windows":excluded,"positive_fraction":mean(v>0 for v in events) if events else None,"median_return":median(events) if events else None},
            "turnover":{"status":"not_in_daily_bar_contract"},"legs":legs[-30:],
            "warning":"波段按实际可见行情根统计；日收益、日共振、隔夜跳空和突破窗口排除已知停牌间隔；未提供交易日历时无法识别未知缺日；周月按聚合观测期统计并排除已知停牌区间；突破样本可能重叠"}
