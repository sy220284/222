"""Date-verified short-line evidence, with source coverage preserved."""
from datetime import date,timedelta
from math import isfinite
from statistics import mean,median
from collections import Counter,defaultdict
from .providers import calendar,_completed,_code
from .p1data import daily_package,canonical_bse
from .market import Pool,sentiment
from .vendor.vibe_shortline import coverage,_minmax,_recent_trend,tags_of,_ths_reasons
from .theme_metrics import weighted_focus,leader_gap,ladder_continuity

def _canonical(code):return canonical_bse(_code(str(code)))

def _price_match(rows,package,day,endpoint):
    if package["as_of"]!=str(day):raise ValueError("盘后包日期不匹配")
    lookup={canonical_bse(r["symbol"]):r for r in package["rows"] if r["status"]=="priced"}
    seen=set()
    for r in rows:
        c=_canonical(r["c"])
        if c in seen:raise ValueError("涨停池证券重复："+c)
        seen.add(c)
        p=lookup.get(c)
        if p is None or not p["previous_close"] or p["previous_close"]<=0:raise ValueError("缺少盘后独立价格："+c)
        price=float(r["p"])/1000
        pct=float(r["zdp"])
        expected=(p["close"]/p["previous_close"]-1)*100
        if not isfinite(price) or not isfinite(pct) or abs(price-p["close"])>.011 or abs(pct-expected)>.16:
            raise ValueError("历史池日期价格核验不通过："+endpoint+" "+c+" "+str(day)+" "+str((price,p["close"],pct,expected)))
    return {"verified_rows":len(seen),"price_source":package["source"],"day":str(day)}

def _money(boards,returns):
    vals=[returns[c] for c in boards if c in returns]
    return {**coverage(vals,len(boards)),"mean":mean(vals) if vals else None,"median":median(vals) if vals else None,
            "positive_rate":sum(v>0 for v in vals)/len(vals) if vals else None}

def session(day,ak=None,request=None,package_loader=daily_package,pool_loader=None):
    from .marketdata import _pool_raw
    _completed(day)
    days=calendar(day-timedelta(days=30),day,ak)
    if len(days)<2 or days[-1]!=day:raise ValueError("目标日不是已完成交易日")
    prev=days[-2];evidence=[];packages={d:package_loader(d) for d in (prev,day)}
    def get(endpoint,d,optional_empty=False):
        from time import sleep
        failures=[]
        for attempt in range(3):
            # Transport errors / rate limits propagate; only inconsistent data
            # snapshots receive a bounded re-read. Never cache a rejected pool.
            try:
                rows,meta=(pool_loader or _pool_raw)(endpoint,d,request)
                if not rows and meta["qdate"]!=d.strftime("%Y%m%d"):
                    if optional_empty and meta["declared_total"]==0:
                        evidence.append({**meta,"requested":str(d),"verified_rows":None,"status":"historical_empty_date_unverified","price_source":packages[d]["source"]})
                        return None
                    raise ValueError("历史空池日期未独立证实："+endpoint)
                if meta["declared_total"] is None:raise ValueError("供应商未提供完整池总数："+endpoint)
                verified=_price_match(rows,packages[d],d,endpoint)
            except ValueError as exc:
                failures.append(str(exc))
                if attempt==2:raise ValueError("历史池三次核验失败："+endpoint+" "+str(d)+"；"+" | ".join(failures)) from exc
                sleep(1);continue
            evidence.append({**meta,**verified,"requested":str(d),"status":"verified","rejected_snapshots":failures})
            return rows
        raise RuntimeError("历史池未完成核验")
    def parse(zt,zb,d):
        boards={};sealed=[]
        for r in zt:
            c=_canonical(r["c"]);n=r["lbc"]
            if type(n) is not int or n<1 or c in boards:raise ValueError("连板池字段无效")
            boards[c]=n;sealed.append({"symbol":c,"name":str(r.get("n","")),"boards":n,"industry":str(r.get("hybk","")),"first_seal":r.get("fbt"),"last_seal":r.get("lbt"),"break_times":r.get("zbc")})
        broken=frozenset(_canonical(r["c"]) for r in zb)
        return Pool(d,boards,broken,True,"Eastmoney verified against TDX"),sealed
    yesterday,prev_sealed=parse(get("getTopicZTPool",prev),get("getTopicZBPool",prev),prev)
    today,sealed=parse(get("getTopicZTPool",day),get("getTopicZBPool",day),day)
    down=get("getTopicDTPool",day,optional_empty=True)
    returns={}
    for r in get("getYesterdayZTPool",day):
        c=_canonical(r["c"])
        if c not in yesterday.boards or r.get("ylbc")!=yesterday.boards[c] or c in returns:raise ValueError("昨日涨停记录不一致")
        returns[c]=float(r["zdp"])/100
    return assemble_session(yesterday,today,sealed,prev_sealed,down,returns,packages[day],evidence,"date-verified Eastmoney vendor pools; not independently complete exchange limit universe")

def assemble_session(yesterday,today,sealed,prev_sealed,down,returns,package,evidence,scope):
    day=today.day
    result=sentiment(yesterday,today,returns)
    groups={}
    for label,cohort in (("1进2",[c for c,n in yesterday.boards.items() if n==1]),("2进3",[c for c,n in yesterday.boards.items() if n==2]),("3板以上晋级",[c for c,n in yesterday.boards.items() if n>=3])):
        n=sum(today.boards.get(c,0)==yesterday.boards[c]+1 for c in cohort)
        groups[label]={"base":len(cohort),"promoted":n,"rate":n/len(cohort) if cohort else None}
    active=[r for r in package["rows"] if r["status"]=="priced" and r["previous_close"] and r["previous_close"]>0 and r["volume_shares"]>0]
    rets=[r["close"]/r["previous_close"]-1 for r in active]
    industry=Counter()
    for r in sealed:
        if r["industry"]:industry[r["industry"]]+=r["boards"]**2
    total=sum(industry.values())
    result.update(previous_date=str(yesterday.day),promotion_tiers=groups,money_effect=_money(yesterday.boards,returns),
        consecutive_premium_detail=_money({c:n for c,n in yesterday.boards.items() if n>=2},returns),
        leader_gap=leader_gap(today.boards),ladder_continuity=ladder_continuity(today.boards),
        limit_down_count=len(down) if down is not None else None,limit_down_status="verified" if down is not None else "historical_empty_date_unverified",industry_focus=[{"industry":k,"weight":v/total} for k,v in industry.most_common()] if total else [],
        breadth={"advance":sum(v>0 for v in rets),"decline":sum(v<0 for v in rets),"flat":sum(v==0 for v in rets),"priced_active":len(rets),"median_return":median(rets) if rets else None,"scope":"TDX package active priced stocks, not independently complete roster"},
        sealed=sealed,previous_sealed=prev_sealed,previous_boards=yesterday.boards,broken=sorted(today.broken),limit_down=sorted(_canonical(r["c"]) for r in down) if down is not None else None,
        settled_returns=returns,evidence=evidence,scope=scope)
    return result

def cycle(sessions):
    if not 5<=len(sessions)<=60:raise ValueError("情绪周期需要5—60个交易日记录")
    days=[r["date"] for r in sessions]
    if days!=sorted(set(days)):raise ValueError("周期日期重复或乱序")
    scopes={r.get("scope_id",r.get("scope")) for r in sessions}
    if len(scopes)>1:raise ValueError("情绪周期不能混用不同市场覆盖范围")
    cols=("limit_up_count","highest_board","broken_rate")
    if any(r.get(k) is None or not isfinite(r[k]) for r in sessions for k in cols):raise ValueError("情绪周期有缺失数据")
    scores=[]
    for i in range(len(sessions)):
        window=sessions[max(0,i-9):i+1]
        a,b,c=(_minmax([r[k] for r in window])[-1] for k in cols)
        scores.append((a+b+1-c)/3)
    last=scores[-1];delta=last-mean(scores[-4:-1])
    phase="高热" if last>=.75 else "低迷" if last<=.25 else "修复" if delta>.1 else "退潮" if delta<-.1 else "震荡"
    return {"date":days[-1],"score":last,"phase":phase,"trend":delta,"history":[{"date":d,"score":s} for d,s in zip(days,scores)],"warning":"逐日前缀归一化；窗口相对评分，非上涨概率"}

def theme_reasons(day):
    import requests
    def http_json(url,**kw):
        r=requests.get(url,**kw);r.raise_for_status();return r.json()
    reasons,note=_ths_reasons(day.strftime("%Y%m%d"),http_json)
    return {"as_of":str(day),"source":"同花顺涨停揭秘","note":note,"reasons":{_canonical(c):r for c,r in reasons.items()}}

def theme_tree(s,current,previous):
    if current["as_of"]!=s["date"] or previous["as_of"]!=s["previous_date"]:raise ValueError("题材日期不匹配")
    groups=defaultdict(lambda:{"sealed":[],"previous":[],"broken":[],"down":[]})
    mapped=[];reason=current["reasons"];prior=previous["reasons"]
    for r in s["sealed"]:
        tags=list(dict.fromkeys(tags_of(reason.get(r["symbol"],""))))
        for tag in tags:
            groups[tag]["sealed"].append(r);mapped.append({"theme":tag,"boards":r["boards"],"confidence":.5})
    for c in s["previous_boards"]:
        for tag in set(tags_of(prior.get(c,""))):groups[tag]["previous"].append(c)
    for key,field in (("broken","broken"),("limit_down","down")):
        for c in s[key] or []:
            for tag in set(tags_of(reason.get(c,prior.get(c,"")))):groups[tag][field].append(c)
    rows=[]
    for tag,g in groups.items():
        n=len(g["sealed"]);p=len(g["previous"]);b=len(g["broken"]);d=len(g["down"])
        from .vendor.vibe_shortline import _state_of
        state=_state_of({"limit_up":n,"highest":max((r["boards"] for r in g["sealed"]),default=0),"prev_members":p,"continuation_rate":len({r["symbol"] for r in g["sealed"]}&set(g["previous"]))/p if p else None,"broken_rate":b/(n+b) if n+b else None,"first_boards":sum(r["boards"]==1 for r in g["sealed"])},has_prev=bool(prior),prev_complete=all(tags_of(prior.get(c,"")) for c in s["previous_boards"]))
        rows.append({"theme":tag,"state":state,**g,"sealed_count":n,"previous_count":p,"first_board_count":sum(r["boards"]==1 for r in g["sealed"]),
            "max_boards":max((r["boards"] for r in g["sealed"]),default=0),
            "continuation_rate":len({r["symbol"] for r in g["sealed"]}&set(g["previous"]))/p if p else None,
            "broken_count":b,"limit_down_count":d if s["limit_down"] is not None else None})
    rows.sort(key=lambda r:(-r["sealed_count"],-r["max_boards"],r["theme"]))
    covered=sum(bool(tags_of(reason.get(r["symbol"],""))) for r in s["sealed"])
    return {"as_of":s["date"],"status":"available" if covered else "unavailable","rows":rows,"source":current["source"],
            "coverage":coverage([1.]*covered,len(s["sealed"])),"previous_coverage":coverage([1. for c in s["previous_boards"] if tags_of(prior.get(c,""))],len(s["previous_boards"])),
            "weighted_focus":weighted_focus(mapped),"warning":"源站事件归因；多标签重复归属，非行业分类，未覆盖证券不填补"}
