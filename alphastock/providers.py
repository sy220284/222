"""AKShare 1.20.70 documented API adapters; no concealed source substitutions."""
from datetime import date,datetime,timezone
from zoneinfo import ZoneInfo
from math import isfinite
from .domain import Series,Bar,symbol

def _ak():
    import akshare as ak
    return ak

def _number(x):
    v=float(x)
    if not isfinite(v): raise ValueError("上游返回非有限数值")
    return v

def _nullable(x):
    try: v=float(x)
    except (TypeError,ValueError): return None
    return v if isfinite(v) else None

def _date(x): return date.fromisoformat(str(x)[:10])
def _records(df,required):
    if df.empty: raise ValueError("上游为空，不能区分无事件与接口不可用")
    if not set(required)<=set(df.columns): raise ValueError("上游字段变化："+str(sorted(set(required)-set(df.columns))))
    return df.to_dict("records")
def _code(c):
    c=str(c).zfill(6)
    if len(c)!=6 or not c.isdigit(): raise ValueError("股票代码无效")
    ex="SH" if c.startswith("6") else "SZ" if c.startswith(("0","3")) else "BJ" if c.startswith(("4","8","92")) else None
    if ex is None: raise ValueError("未知A股交易所")
    return symbol(c+"."+ex)

def _completed(as_of):
    now=datetime.now(ZoneInfo("Asia/Shanghai"))
    if as_of>now.date() or (as_of==now.date() and now.hour<15):
        raise ValueError("研究日期尚未完成日线交易")

def daily(ticker,basis,start,as_of,ak=None):
    _completed(as_of);ak=ak or _ak();ticker=symbol(ticker)
    if start>as_of: raise ValueError("日期范围无效")
    if _code(ticker.split(".")[0])!=ticker: raise ValueError("交易所与代码不匹配")
    # The upstream API selects adjustment explicitly, latest qfq is not a historical anchor.
    if basis=="qfq" and as_of<datetime.now(ZoneInfo("Asia/Shanghai")).date():
        raise ValueError("该数据商前复权锚点为当前；历史研究使用后复权")
    df=ak.stock_zh_a_hist_em(symbol=ticker.split(".")[0],period="daily",start_date=start.strftime("%Y%m%d"),
         end_date=as_of.strftime("%Y%m%d"),adjust={"raw":"","qfq":"qfq","hfq":"hfq"}[basis])
    required=("日期","开盘","最高","最低","收盘","成交量","成交额")
    bars=[]
    for r in _records(df,required):
        d=_date(r["日期"])
        if not start<=d<=as_of: raise ValueError("上游日期越界")
        if "股票代码" in r and _code(r["股票代码"])!=ticker: raise ValueError("上游证券不一致")
        bars.append(Bar(d,*(_number(r[k]) for k in ("开盘","最高","最低","收盘")),100*_number(r["成交量"]),amount=_number(r["成交额"])))
    return Series(ticker,basis,as_of,"AKShare:Eastmoney daily",tuple(sorted(bars,key=lambda b:b.day)),getattr(ak,"__version__","unknown"))

def calendar(start,end,ak=None):
    if start>end:raise ValueError("交易日历区间无效")
    ak=ak or _ak()
    raw=[_date(r["trade_date"]) for r in _records(ak.calendar_trade_date_hist_sina(),("trade_date",))]
    if len(set(raw))!=len(raw):raise ValueError("交易日历包含重复日期")
    dates=sorted(raw)
    if not dates or start<dates[0] or end>dates[-1]: raise ValueError("交易日历范围未被数据源覆盖")
    return [d for d in dates if start<=d<=end]

def quotes(ak=None):
    ak=ak or _ak();df=ak.stock_zh_a_spot_em()
    rows=[]
    for r in _records(df,("代码","名称","最新价","涨跌幅","成交量","成交额")):
        rows.append({"symbol":_code(r["代码"]),"name":str(r["名称"]),"price":_nullable(r["最新价"]),
          "change_pct":_nullable(r["涨跌幅"]),"volume_shares":None if _nullable(r["成交量"]) is None else 100*_number(r["成交量"]),
          "amount_cny":_nullable(r["成交额"]),"turnover_pct":_nullable(r.get("换手率")),
          "pe":_nullable(r.get("市盈率-动态")),"pb":_nullable(r.get("市净率")),"market_cap_cny":_nullable(r.get("总市值"))})
    return {"source":"AKShare:Eastmoney snapshot","observed_at":datetime.now(timezone.utc).isoformat(),"rows":rows,
            "scope":"current_snapshot_only","warning":"供应商未提供逐证券报价时间；不进入历史回测"}

def flows(ticker,start,as_of,ak=None):
    _completed(as_of);ak=ak or _ak();code,ex=symbol(ticker).split(".")
    if start>as_of: raise ValueError("日期无效")
    df=ak.stock_fund_flow_individual_hist_em(symbol=code,market=ex.lower())
    mapping={"主力净流入-净额":"main_net_cny","超大单净流入-净额":"extra_large_net_cny","大单净流入-净额":"large_net_cny",
             "中单净流入-净额":"medium_net_cny","小单净流入-净额":"small_net_cny"}
    rows=[{"day":_date(r["日期"]).isoformat(),**{v:_nullable(r[k]) for k,v in mapping.items()}}
          for r in _records(df,["日期",*mapping]) if start<=_date(r["日期"])<=as_of]
    rows.sort(key=lambda r:r["day"])
    if not rows: raise ValueError("资金数据不覆盖请求时间")
    coverage={k:sum(r[k] is not None for r in rows) for k in mapping.values()}
    totals={k:sum(r[k] for r in rows) if coverage[k]==len(rows) else None for k in mapping.values()}
    return {"symbol":ticker,"as_of":as_of.isoformat(),"source":"AKShare:Eastmoney estimated order-size flow","rows":rows,
            "coverage":coverage,"totals":totals,"warning":"供应商成交单大小归类的资金估计，并非账户真实身份"}

def sector_snapshot(ak=None):
    ak=ak or _ak()
    df=ak.stock_board_industry_name_em()
    rows=[{"name":str(r["板块名称"]),"code":str(r["板块代码"]),"change_pct":_nullable(r["涨跌幅"]),
           "rising":_nullable(r.get("上涨家数")),"falling":_nullable(r.get("下跌家数")),
           "leader":str(r.get("领涨股票",""))} for r in _records(df,("板块名称","板块代码","涨跌幅"))]
    rows.sort(key=lambda r:(r["change_pct"] is None,-(r["change_pct"] or 0)))
    return {"source":"AKShare:Eastmoney industry snapshot","observed_at":datetime.now(timezone.utc).isoformat(),"rows":rows,
            "scope":"current_snapshot_only"}

def limit_pool(day,ak=None):
    from .market import Pool
    _completed(day);ak=ak or _ak()
    d=day.strftime("%Y%m%d")
    # Public endpoint conflates missing with empty; never silently count it as zero.
    sealed=_records(ak.stock_zt_pool_em(date=d),("代码","连板数"))
    broken=_records(ak.stock_zt_pool_zbgc_em(date=d),("代码",))
    boards={}
    for r in sealed:
        c=_code(r["代码"]);n=_number(r["连板数"])
        if n!=int(n) or n<1 or c in boards: raise ValueError("涨停池重复或连板数错误")
        boards[c]=int(n)
    failures=frozenset(_code(r["代码"]) for r in broken)
    # Do not assert full universe coverage when upstream provides no attestation.
    return Pool(day,boards,failures,False,"AKShare:Eastmoney limit pools (coverage unverified)")
