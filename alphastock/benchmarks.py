"""Market price-index feed, distinct from stock OHLC and execution assets."""
from datetime import date
from .domain import Series,Bar,symbol
from .providers import _completed

INDEX_CODES=frozenset(("000001.SH","000016.SH","000300.SH","000905.SH","000852.SH","399001.SZ","399006.SZ","399005.SZ","399300.SZ"))

def baostock_index(ticker,start,end,bs=None):
    _completed(end);ticker=symbol(ticker)
    if ticker not in INDEX_CODES or start>end:raise ValueError("不支持的指数代码或日期")
    if bs is None:
        import baostock as bs
    code,ex=ticker.split(".");vendor=ex.lower()+"."+code
    session=bs.login()
    if session.error_code!="0":raise RuntimeError(session.error_msg)
    try:
        rs=bs.query_history_k_data_plus(vendor,"date,code,open,high,low,close,volume,amount",
            start_date=start.isoformat(),end_date=end.isoformat(),frequency="d",adjustflag="3")
        if rs.error_code!="0":raise RuntimeError(rs.error_msg)
        rows=[]
        while rs.next():
            r=dict(zip(rs.fields,rs.get_row_data(),strict=True))
            d=date.fromisoformat(r["date"])
            if r["code"]!=vendor or not start<=d<=end:raise ValueError("指数来源标识或日期不一致")
            rows.append(Bar(d,*[float(r[k]) for k in ("open","high","low","close","volume")],amount=float(r["amount"])))
        if rs.error_code!="0":raise RuntimeError(rs.error_msg)
        return Series(ticker,"raw",end,"BaoStock:price-index",tuple(rows),getattr(bs,"__version__","0.9.4"),asset_type="index")
    finally:bs.logout()
