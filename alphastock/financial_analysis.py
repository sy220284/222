"""Dated source adapter for the native Vibe-Research calculation library."""
from datetime import date,datetime,timezone
from .domain import symbol
from .providers import _completed
from .financials import financials
from .vendor.vibe_financial import abstract_rows,completeness,ABSTRACT_FIELDS
from .vendor.vibe_calc import formulas,series,earnings,indicators,contracts,display
REVISION="bc2923981ea675d8310e59f2f0f07f1973fac7e9"
MODULES=(formulas,series,earnings,indicators)
FUNCTIONS={n:getattr(m,n) for m in MODULES for n in contracts.ARG_KINDS if hasattr(m,n)}
def calculate(function,arguments):
    error=contracts.validate_contract(function,arguments,FUNCTIONS)
    if error:raise ValueError(error)
    result=FUNCTIONS[function](**arguments)
    return {"function":function,"arguments":arguments,"result":display.attach_display(result),"source":"Vibe-Research/calc","revision":REVISION}

def financial_analysis(ticker,as_of,years=3,ak=None,bs=None):
    _completed(as_of);ticker=symbol(ticker)
    if type(years) is not int or not 2<=years<=8:raise ValueError("财务分析需要2—8年")
    reports=financials(ticker,as_of,years,bs=bs)
    published={}
    for r in reports["rows"]:
        if r["family"]=="profit":
            p=r["report_period"];d=r["published_date"]
            published[p]=max(d,published.get(p,d))
    if ak is None:import akshare as ak
    df=ak.stock_financial_abstract(symbol=ticker.split(".")[0])
    rows,periods=abstract_rows(df,published,years*4)
    out={"symbol":ticker,"as_of":str(as_of),"observed_at":datetime.now(timezone.utc).isoformat(),"source":"Sina financial abstract + BaoStock publication dates + Vibe-Research/calc","revision":REVISION,"quality":"historical_reconstructed","pit_is_exact":False,"evidence":rows,"periods":periods,"missing":[],"calculations":{},"warning":"披露日期独立匹配；当前回填数据可能修订，不作为严格PIT或原始历史版本"}
    completeness(out,periods,8)
    latest=periods[0]
    for field,unit in ABSTRACT_FIELDS.values():
        values={r["period"]:r["value"] for r in rows if r["field"]==field}
        cumulative=[{"period":p,"value":values.get(p)} for p in periods]
        q=series.quarterize(cumulative,unit,money=(unit=="元"))
        qs=q.get("details",{}).get("series",[])
        result={"quarterize":q,"latest_quarter":series.latest_quarter(qs,unit,money=(unit=="元"))}
        if unit=="元":
            for name in ("ttm_sum","ttm_yoy","qoq"):result[name]=getattr(series,name)(qs,latest,unit,money=True)
        out["calculations"][field]=result
    out["status"]="partial" if out["missing"] else "ok"
    return out
