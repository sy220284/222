"""THS date-stamped SH/SZ limit and open-limit pools; TDX independent price checks.
Pagination/time validation adapted from vendored vibe-astock shortline_themes.
Different source scope is explicit; do not mix with Eastmoney all-market pools.
"""
from datetime import date,datetime,timedelta
from zoneinfo import ZoneInfo
from .providers import calendar,_completed
from .p1data import daily_package
from .market import Pool
from .p4market import _canonical,_price_match,assemble_session
from .vendor.vibe_shortline import _THS_URL,_THS_FIELDS,_THS_PAGE,_THS_PAGES,_UA,clean_reason
TZ=ZoneInfo("Asia/Shanghai")

def pool(kind,day,http_json=None):
    _completed(day)
    routes={"sealed":"limit_up_pool","broken":"open_limit_pool"}
    if kind not in routes:raise ValueError("同花顺池种类不支持")
    if http_json is None:
        import requests
        def http_json(url,**kw):
            r=requests.get(url,**kw);r.raise_for_status();return r.json()
    url=_THS_URL.rsplit("/",1)[0]+"/"+routes[kind]
    total=None;seen=set();result=[]
    for page in range(1,_THS_PAGES+1):
        env=http_json(url,params={"page":page,"limit":_THS_PAGE,"field":_THS_FIELDS,"filter":"HS,GEM2STAR","order_field":"330324","order_type":"0","date":day.strftime("%Y%m%d")},headers={"User-Agent":_UA},timeout=15)
        if env.get("status_code")!=0:raise ValueError("同花顺池接口失败")
        data=env.get("data")
        if not isinstance(data,dict) or not isinstance(data.get("info"),list):raise ValueError("同花顺池结构变化")
        p=data.get("page") or {}
        count=int(p["total"])
        if total is not None and total!=count:raise ValueError("同花顺翻页期间总数变化")
        total=count
        actual=data.get("date")
        if actual is not None:
            a=str(actual).replace("-","")
            if a!=day.strftime("%Y%m%d"):raise ValueError("同花顺池日期不匹配："+str(actual))
        rows=data["info"]
        if not rows and (len(seen)<total or not actual):raise ValueError("同花顺空池缺少日期或分页证据")
        for row in rows:
            c=_canonical(row["code"])
            if c.endswith(".BJ") or c in seen:raise ValueError("同花顺池范围或重复异常："+c)
            seen.add(c)
            times=[]
            for key in ("first_limit_up_time","last_limit_up_time"):
                if row.get(key) not in (None,"",0,"0","-"):
                    d=datetime.fromtimestamp(float(row[key]),TZ)
                    if d.date()!=day:raise ValueError("同花顺封板时间与场次不一致："+c)
                    times.append(d.isoformat())
            if not times and not actual:raise ValueError("同花顺行缺少日期证据："+c)
            result.append({"c":row["code"],"symbol":c,"name":str(row.get("name","")),"p":float(row["latest"])*1000,"zdp":float(row["change_rate"]),
                           "first_seal":times[0] if times else None,"last_seal":times[-1] if times else None,
                           "break_times":row.get("open_num"),"high_days":row.get("high_days"),"reason":clean_reason(row["reason_type"]) if isinstance(row.get("reason_type"),str) else ""})
        if len(seen)>=total:break
    else:raise ValueError("同花顺分页超限")
    if total!=len(seen):raise ValueError("同花顺分页总数不一致")
    return result,{"endpoint":routes[kind],"declared_total":total,"verified_date":str(day),"source":url,"scope":"SH/SZ; excludes BJ","pages":page}

def streaks(day,days,load):
    """Exact consecutive membership, not the ambiguous N-days/M-boards label."""
    rows,_=load("sealed",day)
    out={r["symbol"]:1 for r in rows};active=set(out)
    for prior in reversed([d for d in days if d<day]):
        if not active:break
        rr,_=load("sealed",prior);active.intersection_update(r["symbol"] for r in rr)
        for c in active:out[c]+=1
    if active:raise ValueError("连续涨停左边界未闭合："+str(sorted(active)[:5]))
    return out

def session(day,ak=None,package_loader=daily_package,pool_loader=pool):
    _completed(day)
    from functools import lru_cache
    load=lru_cache(maxsize=48)(pool_loader)
    days=calendar(day-timedelta(days=60),day,ak)
    if len(days)<3 or days[-1]!=day:raise ValueError("交易日窗口不足")
    prev=days[-2];evidence=[];packages={d:package_loader(d) for d in (prev,day)}
    def checked(kind,d):
        rr,meta=load(kind,d)
        proof=_price_match(rr,packages[d],d,meta["endpoint"])
        evidence.append({**meta,**proof,"status":"verified","requested":str(d)})
        return rr
    def make(d):
        rr=checked("sealed",d);bb=checked("broken",d)
        heights=streaks(d,days,load);sealed=[]
        for r in rr:
            sealed.append({"symbol":r["symbol"],"name":r["name"],"boards":heights[r["symbol"]],"industry":"","first_seal":r["first_seal"],
                           "last_seal":r["last_seal"],"break_times":r["break_times"],"provider_high_days":r["high_days"],"reason":r["reason"]})
        return Pool(d,heights,frozenset(r["symbol"] for r in bb),True,"THS dated SH/SZ pools + TDX"),sealed
    yesterday,prev_sealed=make(prev);today,sealed=make(day)
    # Direct prior-cohort outcome from independently dated raw closes.
    ret={};lookup={r["symbol"]:r for r in packages[day]["rows"] if r["status"]=="priced"}
    for c in yesterday.boards:
        r=lookup.get(c)
        if r and r["previous_close"] and r["previous_close"]>0 and r["volume_shares"]>0:ret[c]=r["close"]/r["previous_close"]-1
    result=assemble_session(yesterday,today,sealed,prev_sealed,None,ret,packages[day],evidence,"THS date-verified Shanghai/Shenzhen pools, excludes Beijing; raw returns independently from TDX")
    result["limit_down_status"]="not_supplied_by_ths_up_open_pools";result["scope_id"]="ths-shsz"
    return result

def reasons_from_session(s,previous=False):
    rows=s["previous_sealed"] if previous else s["sealed"]
    return {"as_of":s["previous_date"] if previous else s["date"],"source":"同花顺日期化涨停原因","reasons":{r["symbol"]:r["reason"] for r in rows if r.get("reason")}}
