"""P1 adapter boundary: preserve upstream code, normalize only at shared contract."""
from datetime import date,datetime,timezone,timedelta
from zoneinfo import ZoneInfo
from math import isfinite
from .domain import Bar,Series,symbol
from .providers import _completed,calendar
from . import evidence

REVISION="0121f1ed0fa44025c13f96cb8b03062b31fc3938"
CN=ZoneInfo("Asia/Shanghai")
def _vendor():
    from .vendor import a_stock_data
    return a_stock_data

def vendor_code(ticker):
    code,ex=symbol(ticker).split(".")
    return ex.lower()+code

def quote(tickers,upstream=None):
    tickers=[symbol(t) for t in tickers]
    if not 1<=len(tickers)<=100 or len(set(tickers))!=len(tickers):raise ValueError("报价须为1—100只不重复证券")
    v=upstream or _vendor()
    raw=v.tencent_quote([vendor_code(t) for t in tickers])
    now=datetime.now(timezone.utc);rows=[]
    for t in tickers:
        q=dict(raw[vendor_code(t)])
        try: stamp=datetime.strptime(q.pop("quote_time"),"%Y%m%d%H%M%S").replace(tzinfo=CN)
        except (ValueError,TypeError,KeyError) as exc:raise ValueError("腾讯报价缺少可核验时间："+t) from exc
        if stamp>now+timedelta(minutes=1):raise ValueError("报价时间超前")
        for key in ("price","last_close","open","high","low","limit_up","limit_down"):
            if q.get(key) is not None and q[key]<=0:q[key]=None
        if q.get("amount_wan") is not None and q["amount_wan"]<0:raise ValueError("报价成交额无效")
        q.update(symbol=t,quoted_at=stamp.isoformat(),amount_cny=None if q.get("amount_wan") is None else q["amount_wan"]*10000,
                 market_cap_cny=None if q.get("mcap_yi") is None else q["mcap_yi"]*100000000)
        # This is a current observation, not a historical point-in-time reconstruction.
        q["is_stale"]=q.get("is_stale",False) or q.get("price") is None or stamp.date()<now.astimezone(CN).date()
        rows.append(q)
    return {"source":"Tencent via a-stock-data","source_url":"https://qt.gtimg.cn/","revision":REVISION,"observed_at":now.isoformat(),"scope":"current_snapshot_only","rows":rows}

def tencent_daily(ticker,basis,start,end,upstream=None):
    _completed(end);ticker=symbol(ticker)
    if basis!="raw":raise ValueError("腾讯等差复权不直接混入统一比例复权序列；原始行情请选raw")
    if not _stock_code(ticker):raise ValueError("腾讯日线接口仅接受明确A股个股；指数使用指数入口")
    if start>end or ticker.endswith(".BJ"):raise ValueError("腾讯历史仅沪深；北交所使用通达信盘后包")
    v=upstream or _vendor();df=v.tencent_kline(vendor_code(ticker),period="day",adjust="",start=str(start),end=str(end))
    rows=[];urls=set();factor=1 if ticker.startswith(("688","689")) else 100
    for r in df.to_dict("records"):
        d=date.fromisoformat(r["date"])
        if not start<=d<=end or r["code"]!=vendor_code(ticker) or r["adjust"]!="none":raise ValueError("腾讯日线身份、日期或复权口径不一致")
        urls.add(r["source_url"])
        rows.append(Bar(d,r["open"],r["high"],r["low"],r["close"],r["volume"]*factor))
    return Series(ticker,"raw",end,"Tencent:"+",".join(sorted(urls)),tuple(rows),REVISION)

def minute_snapshot(ticker,period="m5",count=120,upstream=None):
    ticker=symbol(ticker);v=upstream or _vendor()
    if not _stock_code(ticker):raise ValueError("分钟接口仅接受A股个股")
    if period not in ("m1","m5","m15","m30","m60") or type(count) is not int or not 1<=count<=320:raise ValueError("分钟参数无效")
    df=v.tencent_kline(vendor_code(ticker),period=period,adjust="",count=count)
    now=datetime.now(CN);rows=[];pending=[];seen=set()
    for r in df.to_dict("records"):
        ts=datetime.strptime(r["datetime"],"%Y-%m-%d %H:%M").replace(tzinfo=CN)
        if r["code"]!=vendor_code(ticker) or ts in seen:raise ValueError("分钟行情身份或时间重复")
        seen.add(ts)
        # Tencent labels a bucket by its end. Never admit an uncompleted bucket as historical.
        if ts>now:
            if ts.date()!=now.date() or ts-now>timedelta(minutes=int(period[1:])+5):
                raise ValueError("分钟行情超出当前可能的未完成区间："+ts.isoformat())
            pending.append(ts.isoformat());continue
        b=Bar(ts.date(),r["open"],r["high"],r["low"],r["close"],r["volume"]*(1 if ticker.startswith(("688","689")) else 100))
        rows.append({"timestamp":ts.isoformat(),"open":b.open,"high":b.high,"low":b.low,"close":b.close,"volume_shares":b.volume,"amount_cny":None,
                     "volume_quality":"provider_reported_lot_conversion" if not ticker.startswith(("688","689")) else "provider_reported_shares","source_url":r["source_url"]})
    return {"symbol":ticker,"basis":"raw","frequency":period,"source":"Tencent via a-stock-data","revision":REVISION,
            "scope":"recent_snapshot_only","observed_at":now.isoformat(),"rows":sorted(rows,key=lambda r:r["timestamp"]),"pending_interval_ends":pending,"warning":"未完成分钟不纳入历史行；成交额缺失，非可直接撮合的完整分钟证据"}

def _stock_code(ticker):
    c,ex=ticker.split(".")
    return (ex=="SH" and c.startswith(("600","601","603","605","688","689"))) or (ex=="SZ" and c.startswith(("000","001","002","003","300","301"))) or (ex=="BJ" and c.startswith(("43","83","87","88","92")))

def canonical_bse(ticker):
    ticker=symbol(ticker)
    if not ticker.endswith(".BJ"):return ticker
    from .vendor.bse_codes import legacy_symbol_map
    return legacy_symbol_map().get(ticker,ticker)

def bse_listing(ak=None):
    # Fetch the same official endpoint directly; preserve the injected adapter
    # for deterministic tests. Current roster never supplies historical coverage.
    from .providers import _records,_date
    from .bse_roster import official_rows
    records=official_rows() if ak is None else _records(ak.stock_info_bj_name_code(),("证券代码","证券简称","上市日期"))
    rows=[];seen=set()
    now=datetime.now(CN)
    for r in records:
        t=canonical_bse(str(r["证券代码"]).zfill(6)+".BJ")
        d=_date(r["上市日期"])
        if t in seen or not _stock_code(t) or d>now.date():raise ValueError("北交所上市名录身份或日期不一致")
        seen.add(t);rows.append({"symbol":t,"name":str(r["证券简称"]),"list_date":str(d)})
    if len(rows)<50:raise ValueError("北交所当前名录异常短")
    return {"source":"BSE:official listedcompany","observed_at":now.isoformat(),"scope":"current_listed_only","rows":rows,
            "warning":"当前在市名录不可作为过去完整名单；无独立历史快照时覆盖比例仍未知"}

def daily_package(day,upstream=None):
    _completed(day);v=upstream or _vendor()
    frame=v.tdx_daily_package(day)
    rows=[];counts={k:0 for k in ("SH","SZ","BJ")};seen=set()
    for r in frame.to_dict("records"):
        t=symbol(r["code"]+"."+r["market"].upper())
        if date.fromisoformat(r["date"])!=day or t in seen:raise ValueError("盘后包日期或证券重复")
        seen.add(t)
        if not _stock_code(t):continue
        # Missing OHLC on inactive instruments is evidence, not a zero price bar.
        valid=all(isfinite(r[k]) and r[k]>0 for k in ("open","high","low","close"))
        if valid:Bar(day,r["open"],r["high"],r["low"],r["close"],r["volume"],amount=r["amount"])
        counts[t.split(".")[1]]+=1
        rows.append({"symbol":t,"name":r["name"],"day":str(day),"open":r["open"] if valid else None,
                     "high":r["high"] if valid else None,"low":r["low"] if valid else None,"close":r["close"],
                     "volume_shares":r["volume"],"amount_cny":r["amount"],"previous_close":r["prev_close"],
                     "status":"priced" if valid else "missing_ohlc","source_url":r["source_url"]})
    if not rows:raise ValueError("盘后包无符合A股号段的记录")
    return {"as_of":str(day),"basis":"raw","source":"TDX daily package via a-stock-data","revision":REVISION,
            "market_counts":counts,"rows":rows,"scope":"provider_package_code_ranges","warning":"号段过滤不等于经过历史证券名录确认的完整上市股票池"}

def baostock_roster(day,bs=None):
    _completed(day)
    if bs is None:import baostock as bs
    session=bs.login()
    if session.error_code!="0":raise RuntimeError(session.error_msg)
    try:
        rs=bs.query_all_stock(day=str(day))
        if rs.error_code!="0":raise RuntimeError(rs.error_msg)
        rows=[];seen=set()
        while rs.next():
            r=dict(zip(rs.fields,rs.get_row_data(),strict=True))
            ex,c=r["code"].split(".");t=symbol(c+"."+ex.upper())
            if not _stock_code(t):continue
            if t in seen or r["tradeStatus"] not in ("0","1"):raise ValueError("历史证券名录重复或状态无效")
            seen.add(t);rows.append({"symbol":t,"name":r["code_name"],"trading":r["tradeStatus"]=="1"})
        if rs.error_code!="0":raise RuntimeError(rs.error_msg)
        if not rows:raise ValueError("历史名录为空，无法证明覆盖")
        return {"as_of":str(day),"source":"BaoStock:query_all_stock","rows":rows,"scope":"SH/SZ vendor historical roster","bj_supported":False}
    finally:bs.logout()

def security_basic(ticker,bs=None):
    ticker=symbol(ticker)
    if ticker.endswith(".BJ"):raise ValueError("BaoStock证券基本信息不覆盖北交所")
    if bs is None:import baostock as bs
    code,ex=ticker.split(".");want=ex.lower()+"."+code
    session=bs.login()
    if session.error_code!="0":raise RuntimeError(session.error_msg)
    try:
        rs=bs.query_stock_basic(code=want)
        if rs.error_code!="0":raise RuntimeError(rs.error_msg)
        rows=[]
        while rs.next():rows.append(dict(zip(rs.fields,rs.get_row_data(),strict=True)))
        if rs.error_code!="0":raise RuntimeError(rs.error_msg)
        if len(rows)!=1 or rows[0]["code"]!=want:raise ValueError("证券身份缺失或不一致")
        r=rows[0]
        return {"symbol":ticker,"name":r["code_name"],"list_date":r["ipoDate"],"delist_date":r["outDate"] or None,"status":r["status"],
                "observed_at":datetime.now(timezone.utc).isoformat(),"source":"BaoStock:query_stock_basic","scope":"observed_security_lifecycle"}
    finally:bs.logout()

def coverage(roster,package):
    if roster["as_of"]!=package["as_of"]:raise ValueError("覆盖对比日期必须一致")
    expected={r["symbol"] for r in roster["rows"] if r["trading"]};observed={r["symbol"] for r in package["rows"] if r["status"]=="priced"}
    out={}
    for ex in ("SH","SZ","BJ"):
        a={t for t in expected if t.endswith("."+ex)};b={t for t in observed if t.endswith("."+ex)}
        out[ex]={"expected_trading":len(a) if ex!="BJ" else None,"observed_priced":len(b),"matched":len(a&b) if ex!="BJ" else None,
                 "coverage":len(a&b)/len(a) if a and ex!="BJ" else None,"missing":sorted(a-b) if ex!="BJ" else None}
    return {"as_of":roster["as_of"],"markets":out,"warning":"北交所缺独立历史名录时不计算覆盖比例；沪深仅以BaoStock供应商名录为分母"}

def sina_adjust(raw,basis="hfq",upstream=None):
    if basis not in ("hfq","qfq"):raise ValueError("比例复权口径无效")
    if raw.basis!="raw" or raw.asset_type!="stock":raise ValueError("复权必须以原始个股行情为输入")
    v=upstream or _vendor()
    all_factors=v.sina_adjust_factor(vendor_code(raw.ticker),"hfq")
    factors=[f for f in all_factors if date.fromisoformat(f["date"])<=raw.as_of]
    dates=[date.fromisoformat(f["date"]) for f in factors]
    if len(set(dates))!=len(dates) or any(not isfinite(f["factor"]) or f["factor"]<=0 for f in factors):raise ValueError("复权因子无效")
    if any("split" in f or "dividend" in f for f in factors):raise ValueError("本接口仅支持个股比例因子")
    if not factors:raise ValueError("截止日无复权因子")
    anchor=max(factors,key=lambda f:f["date"])["factor"]
    values=v.apply_adjust([{"date":str(b.day),"open":b.open,"high":b.high,"low":b.low,"close":b.close} for b in raw.bars],factors,"hfq")
    from dataclasses import replace
    bars=tuple(replace(b,**{k:r[k] if basis=="hfq" else round(getattr(b,k)*r["adj_factor"]/anchor,4) for k in ("open","high","low","close")},
                       limit_up=None,limit_down=None,unlimited=False,opening_volume=None)
               for b,r in zip(raw.bars,values,strict=True))
    return replace(raw,basis=basis,source=raw.source+"+Sina factors (historical reconstructed; not strict publication PIT; anchor="+str(raw.as_of)+")",bars=bars,dataset_version=REVISION)

def sina_hfq(raw,upstream=None):
    return sina_adjust(raw,"hfq",upstream)

def series_coverage(series,start,end,sessions):
    if start>end or end!=series.as_of:raise ValueError("覆盖报告区间无效")
    expected=set(sessions)
    if any(not start<=d<=end for d in expected):raise ValueError("交易日历越界")
    priced={b.day for b in series.bars}
    suspended=set(series.missing_suspended_sessions)|{b.day for b in series.bars if b.suspended is True}
    if not priced<=expected or not suspended<=expected:raise ValueError("数据包含交易日历之外的日期")
    # Missing is not an inferred suspension or an inferred delisting.
    known=priced|suspended;unknown=expected-known
    return {"symbol":series.ticker,"basis":series.basis,"start":str(start),"as_of":str(end),"source":series.source,
            "expected_sessions":len(expected),"observed_bars":len(priced),"known_suspended":[str(d) for d in sorted(suspended)],
            "unknown_sessions":[str(d) for d in sorted(unknown)],"coverage":len(known)/len(expected) if expected else None,
            "status":"complete_calendar_coverage" if expected and not unknown else "partial_or_unknown",
            "warning":"交易所日历不等于证券上市期间；上市前或退市后缺失仍显式显示，不能自动视为停牌"}

def package_series(ticker,start,end,sessions,loader):
    _completed(end);ticker=symbol(ticker)
    if not _stock_code(ticker) or start>end or not 1<=len(sessions)<=120:raise ValueError("盘后包查询范围须为1—120交易日的A股个股")
    if list(sessions)!=sorted(set(sessions)) or any(not start<=d<=end for d in sessions):raise ValueError("日历日期无效")
    requested=ticker;ticker=canonical_bse(ticker)
    bars=[];missing=[];source_symbols=set()
    for d in sessions:
        obj=loader(d)
        if obj["as_of"]!=str(d) or obj["basis"]!="raw":raise ValueError("盘后包口径或日期不一致")
        matches=[r for r in obj["rows"] if canonical_bse(r["symbol"])==ticker]
        if len(matches)>1:raise ValueError("盘后包同一证券重复")
        if not matches or matches[0]["status"]!="priced":
            missing.append(str(d));continue
        r=matches[0];source_symbols.add(r["symbol"])
        bars.append(Bar(d,r["open"],r["high"],r["low"],r["close"],r["volume_shares"],amount=r["amount_cny"]))
    if not bars:raise ValueError("盘后包没有该证券有效行情；不可推断停牌或退市")
    s=Series(ticker,"raw",end,"TDX daily package via a-stock-data; source symbols="+",".join(sorted(source_symbols)),tuple(bars),REVISION)
    return s,{**series_coverage(s,start,end,sessions),"requested_symbol":requested,"source_symbols":sorted(source_symbols),"bse_mapping_revision":"871b5bfd6895068757a33d4fd55408386d058ae4"}
