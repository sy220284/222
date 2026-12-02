"""CSV and CNEquity HTTP MCP. No silent provider substitution."""
import csv,io
from dataclasses import replace
import json
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlparse
from .domain import Bar, Series, symbol

def _optional_number(v):
    return None if v is None or v == "" else float(v)

def _optional_bool(v):
    if v is None or v == "":
        return None
    if v is True or str(v).lower() in ("true","1"):
        return True
    if v is False or str(v).lower() in ("false","0"):
        return False
    raise ValueError("suspended 须为 true/false 或 1/0")

def make_bar(row):
    band=None
    if row.get("session_kind") and row.get("symbol") and row.get("limit_up") in (None,"") and row.get("limit_down") in (None,""):
        from .rules import derive_band
        band=derive_band(row["symbol"],date.fromisoformat(str(row["trade_date"])),_optional_number(row.get("reference_price")),risk_warning=_optional_bool(row.get("risk_warning")),session_kind=row["session_kind"])
    return Bar(date.fromisoformat(str(row["trade_date"])),*(float(row[k]) for k in ("open","high","low","close","volume")),
               suspended=_optional_bool(row.get("suspended")),
               limit_up=band.upper if band else _optional_number(row.get("limit_up")),limit_down=band.lower if band else _optional_number(row.get("limit_down")),amount=_optional_number(row.get("amount")),
               unlimited=band.unlimited if band else (_optional_bool(row.get("unlimited")) is True),opening_volume=_optional_number(row.get("opening_volume")))

def csv_series(path,ticker,basis,as_of):
    return csv_universe(path,basis,as_of)[symbol(ticker)]

class CNEquity:
    """Read-only documented HTTP MCP; local by default, HTTPS for remote."""
    def __init__(self, url, token=None, timeout=30):
        u=urlparse(url)
        if u.scheme!="https" and not (u.scheme=="http" and u.hostname in ("localhost","127.0.0.1","::1")):
            raise ValueError("远程数据接口必须使用 HTTPS")
        self.url,self.token,self.timeout=url,token,timeout
    def call(self, name, args):
        if name not in {"describe_lake","query_bars","query_fundamentals","query_dataset","resolve_symbol"}:
            raise ValueError("未授权的 MCP 工具")
        body={"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":name,"arguments":args}}
        headers={"Content-Type":"application/json","Accept":"application/json"}
        if self.token:
            headers["Authorization"]="Bearer "+self.token
        with urlopen(Request(self.url,json.dumps(body).encode(),headers),timeout=self.timeout) as response:
            data=json.load(response)
        if "error" in data:
            raise RuntimeError(str(data["error"]))
        result=data["result"]
        payload=json.loads(result["content"][0]["text"])
        if result.get("isError"):
            raise RuntimeError(str(payload))
        return payload
    def dataset(self,name,tickers,start,end):
        date_fields={"trading_status":"trade_date","limit_prices":"trade_date","corporate_actions":"ex_date","index_constituents":"as_of_date","industry_members":"as_of_date","fund_flow":"trade_date","margin_trading":"trade_date","dragon_tiger":"trade_date","share_unlock_schedule":"unlock_date","northbound_holdings":"trade_date","valuation_metrics":"trade_date","announcement_index":"announce_date","business_segments":"period_end"}
        allowed=set(date_fields)
        if name not in allowed or start>end or not tickers:raise ValueError("数据集或查询范围无效")
        tickers=list(dict.fromkeys(symbol(t) for t in tickers))
        offset=0;total=None;rows=[];mode=None
        while True:
            p=self.call("query_dataset",{"dataset":name,"symbols":tickers,"start":start.isoformat(),"end":end.isoformat(),"limit":2000,"offset":offset,"include_provenance":True})
            if p.get("dataset")!=name or p.get("offset")!=offset or p.get("returned")!=len(p["rows"]):raise ValueError("数据集分页契约变化")
            if total is None:total=p["total"];mode=p.get("history_mode")
            if p["total"]!=total or p.get("history_mode")!=mode:raise ValueError("分页期间数据版本变化")
            for row in p["rows"]:
                r=dict(zip(p["columns"],row,strict=True))
                if r.get("symbol") not in tickers or not r.get("source"):raise ValueError("证券标识或来源无法核验")
                if not start<=date.fromisoformat(r[date_fields[name]])<=end:raise ValueError("数据集返回日期越界")
                rows.append(r)
            offset+=p["returned"]
            if not p["truncated"]:break
            if not p["returned"]:raise ValueError("分页无进展")
        if offset!=total:raise ValueError("数据集不完整")
        return {"dataset":name,"start":start.isoformat(),"as_of":end.isoformat(),"history_mode":mode,"rows":rows,"source":"CNEquity:"+name}
    def execution_pair(self,ticker,start,end):
        from .domain import finite_number

        ticker=symbol(ticker)
        raw=self.bars(ticker,"raw",start,end);adj=self.bars(ticker,"hfq",start,end)
        if (raw.ticker!=ticker or adj.ticker!=ticker or raw.basis!="raw" or adj.basis!="hfq"
                or raw.as_of!=end or adj.as_of!=end or raw.dataset_version!=adj.dataset_version
                or raw.missing_suspended_sessions!=adj.missing_suspended_sessions
                or [(b.day,b.volume) for b in raw.bars]!=[(b.day,b.volume) for b in adj.bars]):
            raise ValueError("原始价与后复权行情的日期、股数或数据版本不一致")
        def indexed(name):
            rows=self.dataset(name,[ticker],start,end)["rows"];out={}
            for r in rows:
                d=date.fromisoformat(r["trade_date"])
                if not start<=d<=end or d in out:raise ValueError("交易证据日期重复或越界")
                out[d]=r
            return out
        status=indexed("trading_status");bands=indexed("limit_prices")
        bars=[]
        for b in raw.bars:
            st=status.get(b.day);band=bands.get(b.day)
            if not st or type(st.get("is_trading")) is not bool:
                raise ValueError("缺少历史交易状态："+str(b.day))
            trading=st["is_trading"]
            if (b.suspended is not None and b.suspended==trading) or (not trading and b.volume):
                raise ValueError("历史交易状态与原始价快照冲突："+str(b.day))
            if b.opening_volume is not None and b.opening_volume>b.volume:
                raise ValueError("开盘成交股数超过全天成交股数："+str(b.day))
            upper=band.get("up_limit") if band else None
            lower=band.get("down_limit") if band else None
            if trading:
                if not (finite_number(upper) and finite_number(lower)):
                    raise ValueError("缺少实际涨跌停价（无限价例外需要独立证据）："+str(b.day))
                if lower<=0 or upper<lower or b.high>upper+.00001 or b.low<lower-.00001:
                    raise ValueError("实际涨跌停价与原始价格区间冲突："+str(b.day))
            bars.append(replace(b,suspended=not trading,limit_up=upper,limit_down=lower))
        return replace(raw,bars=tuple(bars),source="CNEquity:daily_bars+trading_status+limit_prices"),adj
    def fundamentals(self,ticker,as_of,items=None):
        from .providers import _completed
        _completed(as_of)
        ticker=symbol(ticker)
        self.call("describe_lake",{})
        args={"symbols":[ticker],"as_of":as_of.isoformat(),"pit_mode":"strict","limit":2000}
        if items is not None: args["items"]=items
        page=self.call("query_fundamentals",args)
        if page.get("as_of")!=as_of.isoformat() or page.get("pit_mode")!="strict" or page.get("origin")!="lake":raise ValueError("财报查询时点或来源契约不一致")
        if page.get("truncated") or page.get("returned")!=page.get("total") or page.get("returned")!=len(page["rows"]):
            raise ValueError("财报数据不完整；缩小科目范围")
        rows=[dict(zip(page["columns"],r,strict=True)) for r in page["rows"]]
        if any(r.get("symbol")!=ticker or r.get("pit_is_exact") is not True or date.fromisoformat(r["announce_date"])>as_of for r in rows):
            raise ValueError("财报历史时点未获严格证据")
        return {"symbol":ticker,"as_of":as_of.isoformat(),"source":"CNEquity:fundamentals",
                "pit_mode":"strict","rows":rows,"status":"available" if rows else "unavailable",
                "note":page.get("note")}
    def bars(self,ticker,basis,start,as_of):
        from .providers import _completed
        _completed(as_of)
        ticker=symbol(ticker)
        if basis not in ("raw","qfq","hfq") or start>as_of:
            raise ValueError("日期或复权参数无效")
        self.call("describe_lake",{})
        rows=[]; offset=0; total=None
        while True:
            args={"dataset":"daily_bars","symbols":[ticker],"start":start.isoformat(),"end":as_of.isoformat(),
                  "limit":2000,"offset":offset,"include_provenance":True}
            if basis!="raw":
                args["adjust"]=basis
            page=self.call("query_bars",args)
            if page.get("adjust")!=(None if basis=="raw" else basis):
                raise ValueError("数据源复权口径不一致")
            if total is None:
                total=page["total"]
            if total!=page["total"] or page["offset"]!=offset or len(page["rows"])!=page["returned"]:
                raise ValueError("数据分页期间结果变化")
            for raw in page["rows"]:
                r=dict(zip(page["columns"],raw,strict=True))
                if r.get("symbol")!=ticker:
                    raise ValueError("数据源返回其他证券")
                if not start<=date.fromisoformat(r["trade_date"])<=as_of:raise ValueError("数据湖日期越界")
                if basis!="raw" and r.get("adj_is_exact") is not True:
                    raise ValueError("缺少精确复权因子")
                if r.get("data_version")!="v2":
                    raise ValueError("未确认成交量为股的 v2 数据")
                if basis!="raw":
                    # CNEquity keeps raw OHLC and appends adj_* columns.
                    r={**r,**{k:r["adj_"+k] for k in ("open","high","low","close")}}
                    # Execution evidence belongs to raw prices only.
                    for k in ("limit_up","limit_down","reference_price","session_kind","unlimited","opening_volume"):
                        r.pop(k,None)
                rows.append(make_bar(r))
            offset+=page["returned"]
            if not page["truncated"]:
                break
            if not page["returned"]:
                raise ValueError("分页无进展")
        if offset!=total:
            raise ValueError("数据截断")
        # Never persist token-bearing endpoint in evidence.
        return Series(ticker,basis,as_of,"CNEquity:daily_bars",tuple(sorted(rows,key=lambda b:b.day)),"v2")

def csv_universe(path,basis,as_of):
    return csv_text(Path(path).read_text(encoding="utf-8-sig"),basis,as_of,"csv:"+str(path))

def csv_text(content,basis,as_of,source="csv:upload"):
    if basis not in ("raw","hfq","qfq"): raise ValueError("复权口径无效")
    reader=csv.DictReader(io.StringIO(content.lstrip("\ufeff")),strict=True)
    headers=reader.fieldnames or []
    if len(headers)!=len(set(headers)):raise ValueError("CSV 列名重复")
    required={"symbol","trade_date","open","high","low","close","volume"}
    if not required.issubset(reader.fieldnames or []): raise ValueError("CSV 缺少行情列")
    groups={}
    for r in reader:
        if None in r or any(v is None for v in r.values()):raise ValueError("CSV 第"+str(reader.line_num)+"行列数不匹配")
        if date.fromisoformat(r["trade_date"])<=as_of:
            ticker=symbol(r["symbol"])
            groups.setdefault(ticker,[]).append(make_bar(r))
    if not groups: raise ValueError("截止日无数据")
    return {k:Series(k,basis,as_of,source,tuple(sorted(v,key=lambda b:b.day))) for k,v in groups.items()}

def _baostock_bar(row,ticker):
    r=dict(row)
    if r["tradestatus"] not in ("0","1"):raise ValueError("未知历史交易状态："+ticker+" "+r["date"])
    suspended=r["tradestatus"]=="0";d=date.fromisoformat(r["date"])
    missing=[k for k in ("open","high","low","close","volume") if r.get(k) in (None,"")]
    if missing:
        if suspended:
            if r.get("volume") not in (None,"") and float(r["volume"])!=0:raise ValueError("停牌但成交量非零："+ticker+" "+str(d))
            # Preserve the missing session as evidence, not as an invented price bar.
            return None,d
        raise ValueError("交易日行情字段缺失："+ticker+" "+str(d)+" "+",".join(missing))
    r["trade_date"]=r["date"];r["suspended"]=suspended
    return make_bar(r),None

def baostock_series(ticker,basis,start,as_of,*,session=None):
    """Explicit BaoStock history; shared session for bulk acquisition."""
    from .providers import _completed
    from .baostock_session import session_scope
    _completed(as_of)
    if start>as_of:raise ValueError("日期范围无效")
    ticker=symbol(ticker)
    code,exchange=ticker.split(".")
    if exchange=="BJ":raise ValueError("BaoStock 适配器不覆盖北交所")
    if basis not in ("raw","hfq"):raise ValueError("BaoStock仅支持raw及hfq；前复权历史锚点未证实")
    flag={"raw":"3","hfq":"1"}[basis];want=exchange.lower()+"."+code
    with session_scope(session) as active:
        rows=active.rows("query_history_k_data_plus",want,
            "date,code,open,high,low,close,volume,amount,tradestatus",
            start_date=start.isoformat(),end_date=as_of.isoformat(),frequency="d",adjustflag=flag)
        bars=[];missing_suspended=[]
        for r in rows:
            if r["code"]!=want:raise ValueError("返回了不同证券")
            if not start<=date.fromisoformat(r["date"])<=as_of:raise ValueError("BaoStock返回越界日期")
            bar,gap=_baostock_bar(r,ticker)
            if gap is not None:missing_suspended.append(gap)
            else:bars.append(bar)
        return Series(ticker,basis,as_of,"BaoStock:daily",tuple(bars),getattr(active.bs,"__version__","0.9.4"),tuple(missing_suspended))
