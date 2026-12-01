"""Real dated raw bars + turnover, go-stock estimator (not registered positions)."""
from datetime import date
from .domain import symbol
from .providers import _completed
from .data import _baostock_bar
from .go_stock import distribution,history,UPSTREAM
from .p1data import series_coverage
from .domain import Series
from . import providers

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
    result=distribution(s.bars,turns,bins)
    return {"symbol":ticker,"start":str(start),"as_of":str(as_of),"basis":"raw","algorithm":UPSTREAM,"source":s.source,
            "coverage":cover,"distribution":result,"history":history(s.bars,turns,bins) if include_history else None,
            "warning":"成交量核与换手衰减为上游启发式估算；非实际持仓。原始价格跨除权日成本口径不连续，须分段研究。换手上限98%为原公式限制。",
            "volume_unit":"share","amount_unit":"CNY","turnover_unit":"percent","input_rows":[{"day":str(b.day),"open":b.open,"high":b.high,"low":b.low,"close":b.close,"volume":b.volume,"amount":b.amount,"turnover_pct":t} for b,t in zip(s.bars,turns)]}
