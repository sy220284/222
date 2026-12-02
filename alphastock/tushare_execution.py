"""Authorized direct Tushare historical limits/actions + BaoStock raw trading status.

The model's frozen HFQ input is reused exactly. No calculated substitute for
limits, missing dividends, record dates or unavailable price observations.
"""
import json,os
from datetime import date
from dataclasses import replace
from decimal import Decimal
from math import isfinite
from urllib.request import Request,build_opener
from urllib.error import HTTPError,URLError
from .deepseek import NoRedirect
from .provenance import loads
from .domain import symbol
from .data import baostock_series
from .baostock_session import BaoStockSession

ENDPOINT="https://api.tushare.pro"
EXECUTION_SOURCE="BaoStock:daily+Tushare:stk_limit"
LIMIT_FIELDS=("ts_code","trade_date","pre_close","up_limit","down_limit")
DIVIDEND_FIELDS=("ts_code","div_proc","stk_div","stk_bo_rate","stk_co_rate","cash_div_tax","record_date","ex_date","pay_date","div_listdate","imp_ann_date")

def compact(d):return d.strftime("%Y%m%d")

def day(value):
    if not isinstance(value,str) or len(value)!=8 or not value.isascii() or not value.isdigit():raise ValueError("Tushare历史日期缺失或格式无效")
    return date.fromisoformat(value[:4]+"-"+value[4:6]+"-"+value[6:])

def number(row,k,positive=False):
    v=row.get(k)
    if type(v) not in (int,float) or not isfinite(v) or v<0 or (positive and v==0):
        raise ValueError("Tushare缺少明确数值："+k)
    return v

class Tushare:
    def __init__(self,token=None):
        self.token=token if token is not None else os.environ.get("TUSHARE_TOKEN","")
        if not self.token or any(c.isspace() for c in self.token):raise ValueError("需要有实际历史限价及分红权限的TUSHARE_TOKEN")
    def query(self,api,params,fields):
        if (api,tuple(fields)) not in (("stk_limit",LIMIT_FIELDS),("dividend",DIVIDEND_FIELDS)):
            raise ValueError("未授权的Tushare数据接口")
        req=Request(ENDPOINT,json.dumps({"api_name":api,"token":self.token,"params":params,"fields":",".join(fields)}).encode(),
                    {"Content-Type":"application/json","Accept":"application/json"},method="POST")
        try:
            with build_opener(NoRedirect()).open(req,timeout=45) as response:raw=response.read(8_000_001)
        except HTTPError as e:raise RuntimeError("Tushare HTTP "+str(e.code)) from None
        except (URLError,TimeoutError):raise RuntimeError("Tushare网络连接失败或超时") from None
        if len(raw)>8_000_000:raise ValueError("Tushare响应超出范围")
        result=loads(raw)
        if not isinstance(result,dict) or type(result.get("code")) is not int:raise ValueError("Tushare响应格式错误")
        if result["code"]!=0:raise RuntimeError("Tushare "+api+" 返回错误码 "+str(result["code"])+"；请核查权限及调用限额")
        data=result.get("data")
        if not isinstance(data,dict) or not isinstance(data.get("fields"),list) or len(data["fields"])!=len(fields) or set(data["fields"])!=set(fields) or not isinstance(data.get("items"),list):
            raise ValueError("Tushare响应字段不一致："+api)
        limit=5800 if api=="stk_limit" else 2000
        if len(data["items"])>=limit:raise ValueError("Tushare返回达到单次上限；不能证明完整")
        rows=[]
        for row in data["items"]:
            if not isinstance(row,list) or len(row)!=len(fields):raise ValueError("Tushare响应行长度不一致")
            rows.append(dict(zip(data["fields"],row,strict=True)))
        return rows

def attach_limits(raw,adjusted,rows,start,end):
    if raw.ticker!=adjusted.ticker or raw.basis!="raw" or adjusted.basis!="hfq" or raw.as_of!=end or adjusted.as_of!=end:
        raise ValueError("执行行情与冻结复权身份不一致")
    if [b.day for b in raw.bars]!=[b.day for b in adjusted.bars] or raw.missing_suspended_sessions!=adjusted.missing_suspended_sessions:
        raise ValueError("原始价与冻结复权交易日不一致："+raw.ticker)
    if any(a.volume!=b.volume or (a.suspended is not None and b.suspended!=a.suspended) for a,b in zip(adjusted.bars,raw.bars,strict=True)):
        raise ValueError("冻结行情与新原始行情成交量或停牌状态冲突："+raw.ticker)
    bands={}
    for row in rows:
        d=day(row["trade_date"])
        if row["ts_code"]!=raw.ticker or not start<=d<=end or d in bands:
            raise ValueError("历史限价证券、日期或唯一性异常")
        bands[d]=row
    bars=[]
    for b in raw.bars:
        if type(b.suspended) is not bool:raise ValueError("缺少BaoStock实际交易状态")
        if b.suspended:bars.append(b);continue
        row=bands.get(b.day)
        if row is None:raise ValueError("缺少Tushare实际涨跌停价："+raw.ticker+" "+str(b.day))
        upper=number(row,"up_limit",True);lower=number(row,"down_limit",True)
        ref=number(row,"pre_close",True)
        if not lower<=ref<=upper or b.high>upper+0.00001 or b.low<lower-0.00001:
            raise ValueError("实际限价与参考价或原始行情冲突："+raw.ticker+" "+str(b.day))
        bars.append(replace(b,limit_up=upper,limit_down=lower))
    return replace(raw,bars=tuple(bars),source=EXECUTION_SOURCE)

def dividend_rows(rows,ticker,start,end,sessions):
    """Translate explicit implemented actions; never use proposed distributions."""
    sessions=tuple(sessions);previous={b:a for a,b in zip(sessions,sessions[1:])}
    seen=set();events=[]
    for row in rows:
        if row["ts_code"]!=ticker:raise ValueError("分红返回其他证券")
        if row["div_proc"]!="实施":raise ValueError("分红接口返回非实施记录")
        ex=day(row["ex_date"])
        if not start<=ex<=end:continue
        if ex in seen:raise ValueError("同日多条实施分红记录需独立核验")
        seen.add(ex)
        record=day(row["record_date"]);ann=day(row["imp_ann_date"])
        if previous.get(ex)!=record or ann>record:
            raise ValueError("股权登记日/实施公告日与日历不一致："+ticker+" "+str(ex))
        cash=number(row,"cash_div_tax")
        bonus=number(row,"stk_bo_rate");transfer=number(row,"stk_co_rate");total=number(row,"stk_div")
        if abs(Decimal(str(total))-Decimal(str(bonus))-Decimal(str(transfer)))>Decimal("0.00000001"):
            raise ValueError("送转比例与合计不一致")
        common={"symbol":ticker,"source":"Tushare:dividend","ex_date":str(ex),"record_date":str(record),"implementation_announcement":str(ann)}
        if cash:
            pay=day(row["pay_date"])
            if pay<ex:raise ValueError("实际派息日早于除息日")
            events.append({**common,"action_type":"cash_dividend","cash_dividend":cash,"payment_date":str(pay),"payment_source":"Tushare:dividend.pay_date"})
        if bonus or transfer:
            listing=day(row["div_listdate"])
            if listing<ex:raise ValueError("实际红股上市日早于除权日")
            for kind,ratio,key in (("bonus",bonus,"bonus_ratio"),("transfer",transfer,"transfer_ratio")):
                if ratio:events.append({**common,"action_type":kind,key:ratio,"share_listing_date":str(listing),"share_listing_source":"Tushare:dividend.div_listdate"})
    return sorted(events,key=lambda r:(r["ex_date"],r["action_type"]))

class TushareExecution:
    """Single explicit source configuration; sequential BaoStock acquisition."""
    def __init__(self,universe,calendar,*,api=None,session=None,log=print):
        self.api=api if api is not None else Tushare()
        self.session=session if session is not None else BaoStockSession(log=log)
        self.owned=session is None
        self.universe={s.ticker:s for s in universe}
        self.sessions=tuple(date.fromisoformat(d) for d in calendar["sessions"])
        self.raw_evidence={};self.log=log
    def __enter__(self):return self
    def __exit__(self,*args):
        if self.owned:self.session.close()
    def execution_pair(self,ticker,start,end):
        ticker=symbol(ticker)
        s=self.universe[ticker]
        if s.source!="BaoStock:daily" or s.as_of!=end:raise ValueError("直连模式要求原冻结模型使用BaoStock后复权历史")
        self.log("P5 execution evidence "+ticker)
        adj=replace(s,bars=tuple(b for b in s.bars if start<=b.day<=end),missing_suspended_sessions=tuple(d for d in s.missing_suspended_sessions if start<=d<=end))
        raw=baostock_series(ticker,"raw",start,end,session=self.session)
        rows=self.api.query("stk_limit",{"ts_code":ticker,"start_date":compact(start),"end_date":compact(end)},LIMIT_FIELDS)
        self.raw_evidence[ticker]={"limit_prices":rows}
        return attach_limits(raw,adj,rows,start,end),adj
    def dataset(self,name,tickers,start,end):
        if name!="corporate_actions" or len(tickers)!=1:raise ValueError("执行证据只读接口范围无效")
        ticker=symbol(tickers[0])
        rows=self.api.query("dividend",{"ts_code":ticker,"div_proc":"实施"},DIVIDEND_FIELDS)
        self.raw_evidence[ticker]["dividend"]=rows
        return {"dataset":name,"start":str(start),"as_of":str(end),"source":"Tushare:dividend",
                "rows":dividend_rows(rows,ticker,start,end,self.sessions),
                "provider_evidence":self.raw_evidence.pop(ticker)}
