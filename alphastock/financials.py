"""Explicit historical reconstruction and dated financial research."""
from datetime import date,datetime,timezone
from .domain import symbol
from .providers import _completed,_nullable

def financials(ticker,as_of,years=2,bs=None):
    _completed(as_of);ticker=symbol(ticker)
    if type(years) is not int or not 1<=years<=8:raise ValueError("财报回看年数1—8")
    code,ex=ticker.split(".")
    if ex=="BJ":raise ValueError("BaoStock财务接口不覆盖北交所")
    vendor=ex.lower()+"."+code
    if bs is None:import baostock as bs
    login=bs.login()
    if login.error_code!="0":raise RuntimeError(login.error_msg)
    rows=[];coverage={};excluded={}
    try:
        for family in ("profit","balance","cash_flow","growth","operation","dupont"):
            fn=getattr(bs,"query_"+family+"_data");seen=set();count=0;missing=0
            for y in range(as_of.year-years+1,as_of.year+1):
                for q in range(1,5):
                    if y==as_of.year and q>(as_of.month-1)//3+1:continue
                    rs=fn(code=vendor,year=y,quarter=q)
                    if rs.error_code!="0":raise RuntimeError(rs.error_msg)
                    while rs.next():
                        r=dict(zip(rs.fields,rs.get_row_data(),strict=True))
                        if r["code"]!=vendor:raise ValueError("财报证券不一致")
                        if not r.get("pubDate") or not r.get("statDate"):missing+=1;continue
                        pub=date.fromisoformat(r["pubDate"]);period=date.fromisoformat(r["statDate"])
                        if pub<period or period.year!=y or (period.month-1)//3+1!=q:raise ValueError("财报日期无效")
                        if pub>as_of:continue
                        key=(pub,period)
                        if key in seen:raise ValueError("财报版本重复")
                        seen.add(key);count+=1
                        rows.append({"family":family,"report_period":str(period),"published_date":str(pub),"values":{k:_nullable(v) for k,v in r.items() if k not in ("code","pubDate","statDate")}})
                    if rs.error_code!="0":raise RuntimeError(rs.error_msg)
            coverage[family]=count;excluded[family]=missing
    finally:bs.logout()
    if not rows:raise ValueError("财务数据无可核实披露日期")
    return {"symbol":ticker,"as_of":str(as_of),"observed_at":datetime.now(timezone.utc).isoformat(),"source":"BaoStock quarterly financials","quality":"historical_reconstructed","pit_is_exact":False,"coverage":coverage,"missing_publication_dates":excluded,"rows":sorted(rows,key=lambda r:(r["report_period"],r["family"],r["published_date"])),"warning":"回填财务数值可能经过事后修订，不进入严格PIT训练；严格财报另用CNEquity"}

def sina_flow(ticker,start,as_of,days=60):
    """Port of a-stock-data fund_flow_backup @0121f1ed0fa44025c13f96cb8b03062b31fc3938; preserve original provider fields."""
    import urllib.request,json
    from .p1data import vendor_code
    _completed(as_of);ticker=symbol(ticker)
    if start>as_of or type(days) is not int or not 1<=days<=120:raise ValueError("新浪资金流请求无效")
    url="https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/MoneyFlow.ssl_qsfx_zjlrqs?page=1&num="+str(days)+"&sort=opendate&asc=0&daima="+vendor_code(ticker)
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":"https://finance.sina.com.cn/"})
    with urllib.request.urlopen(req,timeout=15) as r:payload=r.read().decode("utf-8")
    raw=json.loads(payload[payload.index("["):payload.rindex("]")+1])
    rows=[];seen=set()
    for r in raw:
        d=date.fromisoformat(r["opendate"])
        if d in seen:raise ValueError("新浪资金日期重复")
        seen.add(d)
        if start<=d<=as_of:rows.append({"day":str(d),"close":_nullable(r.get("trade")),"net_amount_provider":_nullable(r.get("netamount")),"turnover_provider":_nullable(r.get("turnover"))})
    if not rows:raise ValueError("新浪资金数据不覆盖请求时间")
    return {"symbol":ticker,"as_of":str(as_of),"source":"Sina MoneyFlow.ssl_qsfx_zjlrqs","source_url":url,"rows":sorted(rows,key=lambda r:r["day"]),"observed_at":datetime.now(timezone.utc).isoformat(),"quality":"provider_estimate","warning":"保留新浪原始口径，未与东财主力资金口径合并"}
