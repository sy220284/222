"""Real dated raw bars + turnover, go-stock estimator (not registered positions)."""
from datetime import date
from .domain import symbol
from .providers import _completed
from .data import _baostock_bar,baostock_series
from .go_stock import distribution,history,UPSTREAM
from .p1data import series_coverage
from .domain import Series,Bar
from math import isfinite
from . import providers

def rebase_cost_bars(raw,adjusted):
    """Convert each past cost to the cutoff's raw-price scale, using paired HFQ/raw bars."""
    if raw.ticker!=adjusted.ticker or raw.basis!="raw" or adjusted.basis!="hfq" or raw.as_of!=adjusted.as_of or [b.day for b in raw.bars]!=[b.day for b in adjusted.bars]:raise ValueError("筹码原始与复权序列不匹配")
    anchor=adjusted.bars[-1].close/raw.bars[-1].close
    out=[]
    for b,a in zip(raw.bars,adjusted.bars):
        scale=(a.close/b.close)/anchor
        if not isfinite(scale) or scale<=0:raise ValueError("价格复权比例异常")
        out.append(Bar(b.day,b.open*scale,b.high*scale,b.low*scale,b.close*scale,b.volume,amount=None if b.amount is None else b.amount*scale))
    return tuple(out)

def normalized_history(raw,adjusted,turns,bins):
    if len(raw.bars)>500:raise ValueError("逐日筹码历史最多500根")
    rows=[]
    for i,b in enumerate(raw.bars):
        r=distribution(rebase_cost_bars(raw.prefix(b.day),adjusted.prefix(b.day)),turns[:i+1],bins)
        rows.append({"day":str(b.day),"avg_cost":r["avg_cost"],"profit_ratio":r["profit_ratio"],"status":r["status"]})
    return rows

def baostock_chip(ticker,start,as_of,bins=50,include_history=False):
    _completed(as_of);ticker=symbol(ticker)
    if start>as_of:raise ValueError("日期范围无效")
    code,exchange=ticker.split(".")
    if exchange=="BJ":raise ValueError("BaoStock不提供北交所换手率，本模型不伪造")
    import baostock as bs
    session=bs.login()
    if session.error_code!="0":raise RuntimeError(session.error_msg)
    try:
        rs=bs.query_history_k_data_plus(exchange.lower()+"."+code,"date,code,open,high,low,close,volume,amount,tradestatus,turn",
            start_date=str(start),end_date=str(as_of),frequency="d",adjustflag="3")
        if rs.error_code!="0":raise RuntimeError(rs.error_msg)
        bars=[];turns=[];gaps=[]
        while rs.next():
            r=dict(zip(rs.fields,rs.get_row_data(),strict=True))
            if r["code"]!=exchange.lower()+"."+code or not start<=date.fromisoformat(r["date"])<=as_of:raise ValueError("上游证券或日期不一致")
            b,gap=_baostock_bar(r,ticker)
            if gap is not None:gaps.append(gap);continue
            if r["turn"]=="":raise ValueError("实际换手率缺失："+r["date"])
            turns.append(float(r["turn"]));bars.append(b)
        if rs.error_code!="0":raise RuntimeError(rs.error_msg)
    finally:bs.logout()
    s=Series(ticker,"raw",as_of,"BaoStock:daily+turn",tuple(bars),getattr(bs,"__version__","unknown"),tuple(gaps))
    cover=series_coverage(s,start,as_of,providers.calendar(start,as_of))
    if cover["status"]!="complete_calendar_coverage":raise ValueError("筹码输入存在未知交易日")
    adjusted=baostock_series(ticker,"hfq",start,as_of)
    costs=rebase_cost_bars(s,adjusted)
    result=distribution(costs,turns,bins)
    from .chip_special import analyze
    triangular=analyze(costs,s.bars,turns)
    return {"symbol":ticker,"start":str(start),"as_of":str(as_of),"basis":"raw","algorithm":UPSTREAM,"source":s.source,
            "coverage":cover,"distribution":result,"triangular":triangular,"history":normalized_history(s,adjusted,turns,bins) if include_history else None,
            "warning":"成交量核与换手衰减为上游启发式估算；非实际持仓。成本按配对后复权比例归一到各自截止日原价；历史成交股数仍为当时实际股数，不等同公司行动后的持股数量。换手上限98%为原公式限制。",
            "volume_unit":"share","amount_unit":"CNY","turnover_unit":"percent","cost_basis":"each_cutoff_raw_price_scale","adjustment_source":adjusted.source,"input_rows":[{"day":str(b.day),"open":b.open,"high":b.high,"low":b.low,"close":b.close,"volume":b.volume,"amount":b.amount,"turnover_pct":t,"hfq_close":a.close} for b,t,a in zip(s.bars,turns,adjusted.bars)]}
