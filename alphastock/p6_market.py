"""Explicit ordinary-session research adapter. Rule-derived bands are not exchange observations."""
from dataclasses import replace
from datetime import date,datetime,timedelta
from decimal import Decimal
from .rules import derive_band
from .data import _baostock_bar
from .domain import Series,symbol
from .minute import Minute,CN
from .p5_validation import digest

SOURCE="BaoStock:raw_daily+dated_ordinary_rule_assumption"

def daily_pair(ticker,rows,adjusted,sessions,lifecycle):
    ticker=symbol(ticker);code,exchange=ticker.split(".");want=exchange.lower()+"."+code
    days=list(sessions)
    if not days or days!=sorted(set(days)) or adjusted.ticker!=ticker or adjusted.basis!="hfq" or adjusted.as_of!=days[-1]:
        raise ValueError("真实行情验证身份或日历错误")
    if lifecycle["symbol"]!=ticker or not lifecycle["list_date"] or date.fromisoformat(lifecycle["list_date"])>days[0]-timedelta(days=365) or (lifecycle["delist_date"] and date.fromisoformat(lifecycle["delist_date"])<=days[-1]):
        raise ValueError("仅适用明确已上市满一年且未退市的普通交易阶段研究")
    if [date.fromisoformat(r["date"]) for r in rows]!=days or [b.day for b in adjusted.bars]!=days or adjusted.missing_suspended_sessions:
        raise ValueError("实际日线未完整覆盖交易日")
    bars=[]
    for r in rows:
        if r["code"]!=want or r["adjustflag"]!="3" or r["isST"] not in ("0","1") or r["tradestatus"]!="1":
            raise ValueError("普通交易日研究需要明确原始价、ST与交易状态")
        b,gap=_baostock_bar(r,ticker)
        if gap or b.volume<=0:raise ValueError("普通交易日缺实际成交")
        band=derive_band(ticker,b.day,float(r["preclose"]),risk_warning=r["isST"]=="1",session_kind="ordinary")
        if b.high>band.upper+.000001 or b.low<band.lower-.000001:
            raise ValueError("普通限价假设与实际OHLC冲突："+ticker+" "+str(b.day))
        bars.append(replace(b,limit_up=band.upper,limit_down=band.lower))
    for i in range(1,len(bars)):
        ratio=(adjusted.bars[i].close/bars[i].close)/(adjusted.bars[i-1].close/bars[i-1].close)
        if abs(ratio-1)>.0005:raise ValueError("固定无公司行动试验窗口内存在复权变化："+ticker+" "+str(days[i]))
    raw=Series(ticker,"raw",days[-1],SOURCE,tuple(bars),adjusted.dataset_version)
    return raw,{"limit_evidence":"rule_derived_research_assumption","not_exchange_observed":True,"source":"BaoStock:query_history_k_data_plus",
                "raw_provider_digest":digest(rows),"lifecycle_digest":digest(lifecycle),
                "limitations":["普通交易阶段为明确研究假设；上市时长不证明没有其他交易所临时例外","无实际开盘队列或成交容量证据"]}

def minutes(ticker,rows,daily,days):
    ticker=symbol(ticker);code,exchange=ticker.split(".");want=exchange.lower()+"."+code
    daily_map={b.day:b for b in daily.bars}
    if daily.ticker!=ticker or daily.source!=SOURCE or not days or list(days)!=sorted(set(days)) or not set(days)<=set(daily_map):
        raise ValueError("分钟输入缺对应日线")
    by={d:[] for d in days}
    for r in rows:
        if r["code"]!=want or r["adjustflag"]!="3":raise ValueError("分钟证券或复权标志错误")
        d=date.fromisoformat(r["date"]);stamp=r["time"]
        if d not in by or len(stamp)!=17 or not stamp.isdigit():raise ValueError("分钟日期或时间错误")
        end=datetime.strptime(stamp[:14],"%Y%m%d%H%M%S").replace(tzinfo=CN)
        if end.date()!=d or end.second or stamp[14:]!="000":raise ValueError("分钟端点不一致")
        q=Decimal(r["volume"])
        if q!=int(q):raise ValueError("成交量不是整数股")
        b=daily_map[d]
        m=Minute(ticker,end-timedelta(minutes=5),end,*(float(r[k]) for k in ("open","high","low","close")),int(q),float(r["amount"]),
                 False,b.limit_up,b.limit_down,source="BaoStock:5min+dated_ordinary_rule_assumption")
        if m.high>b.limit_up+.000001 or m.low<b.limit_down-.000001:raise ValueError("分钟价格超出规则假设")
        by[d].append(m)
    result=[]
    for d in days:
        expected=[datetime.combine(d,datetime.strptime(t,"%H:%M").time(),CN)+timedelta(minutes=5*i) for t in ("09:30","13:00") for i in range(1,25)]
        bars=by[d]
        if [b.end for b in bars]!=expected:raise ValueError("分钟交易窗口不完整或乱序："+str(d))
        # Actual minute volume and daily volume must agree, within one share.
        observed=sum(b.volume for b in bars);expected_volume=daily_map[d].volume
        observed_amount=sum(b.amount for b in bars);expected_amount=daily_map[d].amount
        if abs(observed-expected_volume)>1:
            raise ValueError("分钟与日线成交股数不一致："+str(d)+
                " minute_volume="+str(observed)+" daily_volume="+str(expected_volume)+
                " minute_amount="+str(observed_amount)+" daily_amount="+str(expected_amount)+
                " first_bucket_volume="+str(bars[0].volume)+" last_bucket_volume="+str(bars[-1].volume))
        result.extend(bars)
    return result
