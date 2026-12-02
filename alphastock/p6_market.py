"""Explicit ordinary-session research adapter. Rule-derived bands are not exchange observations."""
from dataclasses import replace
from datetime import date,datetime,timedelta
from decimal import Decimal
from .rules import derive_band,money
from .data import _baostock_bar
from .domain import Series,symbol
from .minute import Minute,CN
from .p5_validation import digest

SOURCE="BaoStock:raw_daily+dated_ordinary_rule_assumption"

def daily_pair(ticker,rows,adjusted,sessions,lifecycle,actions=()):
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
    raw=Series(ticker,"raw",days[-1],SOURCE,tuple(bars),adjusted.dataset_version)
    from .p5_cost import check_action_coverage
    from .settlement import validate_record_days
    if len({e.day for e in actions})!=len(actions) or any(e.day not in days for e in actions):raise ValueError("公司行动不在固定窗口")
    validate_record_days(actions,days)
    check_action_coverage(raw,adjusted,actions)
    return raw,{"limit_evidence":"rule_derived_research_assumption","not_exchange_observed":True,"source":"BaoStock:query_history_k_data_plus",
                "raw_provider_digest":digest(rows),"lifecycle_digest":digest(lifecycle),
                "limitations":["普通交易阶段为明确研究假设；上市时长不证明没有其他交易所临时例外","无实际开盘队列或成交容量证据"]}

def _minute_inputs(ticker,rows,daily,days):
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
    for d in days:
        expected=[datetime.combine(d,datetime.strptime(t,"%H:%M").time(),CN)+timedelta(minutes=5*i) for t in ("09:30","13:00") for i in range(1,25)]
        if [b.end for b in by[d]]!=expected:raise ValueError("分钟交易窗口不完整或乱序："+str(d))
    return daily_map,by

def _session_comparison(bars,daily):
    """Identical daily reconciliation for diagnostics and execution acceptance."""
    traded=[b for b in bars if b.volume>0]
    shares=sum(b.volume for b in bars)
    amount=sum((Decimal(str(b.amount)) for b in bars),Decimal(0))
    prices=[money(traded[0].open),max(money(b.high) for b in traded),
            min(money(b.low) for b in traded),money(traded[-1].close)] if traded else []
    expected=[money(getattr(daily,k)) for k in ("open","high","low","close")]
    relative=float(abs(amount-Decimal(str(daily.amount)))/Decimal(str(daily.amount))) if daily.amount is not None and daily.amount>0 else None
    return {"minute_volume":shares,"daily_volume":daily.volume,"minute_amount":float(amount),
            "daily_amount":daily.amount,"minute_ohlc":list(map(float,prices)),
            "daily_ohlc":list(map(float,expected)),"share_match":abs(shares-daily.volume)<=1,
            "price_match":prices==expected,"amount_relative_diff":relative,
            "amount_match":relative is not None and relative<=.0001}

def minute_coverage_audit(ticker,rows,daily,days,packages):
    """Compare independent sources without silently changing trading volume."""
    daily_map,by=_minute_inputs(ticker,rows,daily,days)
    results=[]
    for d in days:
        package=packages[d]
        if package.get("as_of")!=str(d) or package.get("basis")!="raw" or package.get("source")!="TDX daily package via a-stock-data":
            raise ValueError("独立盘后包身份不匹配")
        matches=[r for r in package["rows"] if r["symbol"]==ticker]
        if len(matches)!=1 or matches[0]["status"]!="priced" or matches[0]["day"]!=str(d):
            raise ValueError("独立盘后包缺唯一有价证券："+str(d))
        q=matches[0];b=daily_map[d];bars=by[d]
        comparison=_session_comparison(bars,b)
        mv=comparison["minute_volume"];ma=comparison["minute_amount"]
        if q["volume_shares"]<=0 or q["amount_cny"]<=0 or b.volume<=0 or b.amount is None or b.amount<=0:
            raise ValueError("日线成交量额缺失")
        tv=q["volume_shares"]
        tdx_amount_rel=abs(Decimal(str(ma))-Decimal(str(q["amount_cny"])))/Decimal(str(q["amount_cny"]))
        tdx_prices=[money(q[k]) for k in ("open","high","low","close")]
        results.append({"day":str(d),"minute_buckets":len(bars),**comparison,"tdx_volume":tv,
                        "tdx_amount":q["amount_cny"],"minute_tdx_price_match":list(map(float,tdx_prices))==comparison["minute_ohlc"],
                        "minute_tdx_amount_match":tdx_amount_rel<=Decimal(".0001"),
                        "minute_minus_daily_shares":mv-b.volume,"minute_minus_tdx_shares":mv-tv,
                        "tdx_minus_daily_shares":tv-b.volume,"minute_daily_match":abs(mv-b.volume)<=1,
                        "minute_tdx_match":abs(mv-tv)<=1,"daily_tdx_match":abs(b.volume-tv)<=1,
                        "tdx_ohlc":[q[k] for k in ("open","high","low","close")],
                        "package_digest":digest(package)})
    return {"ticker":ticker,"days":results,"strict_full_day_pass":all(r["share_match"] and r["price_match"] and r["amount_match"] for r in results),
            "cross_source_volume_match":all(r["minute_tdx_match"] and r["daily_tdx_match"] for r in results),
            "cross_source_full_day_match":all(r["share_match"] and r["price_match"] and r["amount_match"] and r["minute_tdx_match"] and r["daily_tdx_match"] and r["minute_tdx_price_match"] and r["minute_tdx_amount_match"] for r in results),
            "minute_provider_digest":digest(rows),"production_allowed":False,
            "note":"独立数据诊断；不调整或缩放分钟量额，不代替严格分钟验收"}

def minutes(ticker,rows,daily,days):
    daily_map,by=_minute_inputs(ticker,rows,daily,days)
    result=[]
    for d in days:
        bars=by[d]
        audit=_session_comparison(bars,daily_map[d])
        if not (audit["share_match"] and audit["price_match"] and audit["amount_match"]):
            raise ValueError("分钟与日线股数/成交额/OHLC对账失败："+str(d)+" "+str(audit))
        result.extend(bars)
    return result
