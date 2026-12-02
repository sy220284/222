"""BaoStock implemented cash/bonus/capital transfer events with explicit dates."""
from datetime import date
from decimal import Decimal
from math import isfinite
from .domain import symbol
from .settlement import CorporateAction,validate_record_days
from .p5_validation import digest
from .baostock_session import session_scope

SOURCE="BaoStock:query_dividend_data"
def _amount(row,key):
    v=row.get(key)
    if v in (None,""):raise ValueError("公司行动缺明确数值："+key)
    x=Decimal(str(v))
    if not x.is_finite() or x<0:raise ValueError("公司行动数值无效："+key)
    return x

def parse_dividends(ticker,rows,days):
    ticker=symbol(ticker);code,ex=ticker.split(".");want=ex.lower()+"."+code
    if not days or list(days)!=sorted(set(days)):raise ValueError("公司行动日历无效")
    events=[];seen=set()
    for r in rows:
        if r.get("code")!=want:raise ValueError("公司行动证券错误")
        if not r.get("dividOperateDate"):continue # unimplemented plans are not events
        d=date.fromisoformat(r["dividOperateDate"])
        if not days[0]<=d<=days[-1]:continue
        if d not in days or d in seen:raise ValueError("公司行动日期异常或重复")
        seen.add(d)
        record=date.fromisoformat(r["dividRegistDate"])
        announced=date.fromisoformat(r["dividPlanDate"])
        if announced>record or record>=d:raise ValueError("分派公告/登记/除权日期冲突")
        cash=_amount(r,"dividCashPsBeforeTax")
        stock=_amount(r,"dividStocksPs");transfer=_amount(r,"dividReserveToStockPs")
        if not cash and not stock and not transfer:raise ValueError("无有效权益数值")
        pay=date.fromisoformat(r["dividPayDate"]) if cash else None
        listed=date.fromisoformat(r["dividStockMarketDate"]) if stock or transfer else None
        events.append(CorporateAction(d,float(cash),float(1+stock+transfer),SOURCE,pay,listed,record))
    events.sort(key=lambda e:e.day);validate_record_days(events,days)
    return events

def fetch_dividends(ticker,days,session=None):
    ticker=symbol(ticker);code,ex=ticker.split(".")
    if ex=="BJ":raise ValueError("BaoStock不覆盖北交所公司行动")
    if not days:raise ValueError("缺少交易日历")
    rows=[]
    with session_scope(session) as s:
        for year in range(days[0].year,days[-1].year+1):
            rows+=s.rows("query_dividend_data",code=ex.lower()+"."+code,year=str(year),yearType="operate")
    events=parse_dividends(ticker,rows,days)
    return events,{"source":SOURCE,"provider_digest":digest(rows),"rows":rows}
