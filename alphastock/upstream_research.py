"""Common evidence adapter for upstream corporate and macro data."""
from datetime import date,datetime,timezone
from zoneinfo import ZoneInfo
from .domain import symbol
from .p1data import _stock_code,vendor_code
REVISION="0121f1ed0fa44025c13f96cb8b03062b31fc3938"
CN=ZoneInfo("Asia/Shanghai")
CORPORATE_TYPES=("earnings-forecast","institution-survey","holder-trades","buyback","pledge","lockup","margin","block-trade","holder-count","dividend")
MACRO_TYPES=("pmi","social-financing","yield-curve","repo-fr","repo-fdr","lpr","calendar")
def _rows(frame):
    import json
    return json.loads(frame.to_json(orient="records",force_ascii=False,date_format="iso"))
def _now():return datetime.now(timezone.utc)
def _bounds(start,end):
    if not start<=end<=_now().astimezone(CN).date():raise ValueError("研究日期范围无效")
def _envelope(kind,start,end,rows,url,quality="historical_reconstructed",**extra):
    return {"dataset":kind,"start":str(start),"as_of":str(end),"rows":rows,"source":"a-stock-data",
            "source_url":url,"revision":REVISION,"observed_at":_now().isoformat(),"quality":quality,
            "pit_is_exact":False,"status":"available" if rows else "empty_unverified",**extra}

def ipo_schedule(limit=100):
    from .vendor.a_stock_events import DATACENTER_URL, ipo_calendar

    if type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError("新股日历最多查询500条")
    rows = _rows(ipo_calendar(limit=limit))
    observed = _now()
    today = observed.astimezone(CN).date().isoformat()
    return {
        "dataset": "ipo-calendar",
        "as_of": today,
        "observed_at": observed.isoformat(),
        "source": "a-stock-data",
        "source_url": DATACENTER_URL + "?reportName=RPTA_APP_IPOAPPLY",
        "revision": REVISION,
        "quality": "current_schedule",
        "pit_is_exact": False,
        "status": "available" if rows else "empty_unverified",
        "rows": rows,
        "limitations": ["当前供应商快照，含未来申购排期，未定价字段保留空值"],
    }
# Exact report and field contract from upstream sections 3.6 / 4.1–4.4,
# using upstream strict paginator rather than legacy first-page/zero defaults.
RAW_REPORTS={"lockup":("RPT_LIFT_STAGE","SECURITY_CODE","FREE_DATE"),
 "margin":("RPTA_WEB_RZRQ_GGMX","SCODE","DATE"),"block-trade":("RPT_DATA_BLOCKTRADE","SECURITY_CODE","TRADE_DATE"),
 "holder-count":("RPT_HOLDERNUMLATEST","SECURITY_CODE","END_DATE"),"dividend":("RPT_SHAREBONUS_DET","SECURITY_CODE","EX_DIVIDEND_DATE")}
def corporate(kind,ticker,start,as_of,detail=False):
    from .vendor import a_stock_events as v
    _bounds(start,as_of);ticker=symbol(ticker)
    if not _stock_code(ticker) or kind not in CORPORATE_TYPES or type(detail) is not bool:raise ValueError("专项类型或证券无效")
    code=vendor_code(ticker)
    if kind in RAW_REPORTS:
        report,key,field=RAW_REPORTS[kind]
        f=f"""({key}="{ticker[:6]}")({field}>='{start}')({field}<='{as_of}')"""
        rows=v._em_event_rows(report,f,field,"-1",5000,True,equal={key:ticker[:6]},dates={field:(str(start),str(as_of))})
        if len(rows)>=5000:raise ValueError("查询达上限，请缩小区间")
        return _envelope(kind,start,as_of,rows,v.DATACENTER_URL+"?reportName="+report,symbol=ticker,date_field=field,
          warning="保留上游原始字段单位；按事件或统计日期回溯，披露时点未独立验证，不进入严格历史训练")
    if kind=="earnings-forecast":frame=v.earnings_forecast(code,limit=5000,start=str(start),end=str(as_of));field="notice_date"
    elif kind=="institution-survey":frame=v.institution_survey(code,start=str(start),end=str(as_of),detail=detail,limit=5000);field="notice_date"
    elif kind=="holder-trades":frame=v.holder_trades(code,start=str(start),end=str(as_of),limit=5000);field="notice_date"
    elif kind=="buyback":frame=v.share_buyback(code,limit=5000);field="latest_notice"
    else:frame=v.equity_pledge(code=code,limit=5000);field="date"
    if len(frame)>=5000:raise ValueError("查询达上限，完整性未证实")
    rows=_rows(frame)
    if any(r["code"]!=ticker[:6] or not r.get(field) for r in rows):raise ValueError("证券或日期合同错误")
    url=rows[0]["source_url"] if rows else v.DATACENTER_URL
    rows=[r for r in rows if str(start)<=r[field]<=str(as_of)]
    return _envelope(kind,start,as_of,rows,url,symbol=ticker,date_field=field,
      warning="当前供应商回填，旧版本与事后修订未验证；回购仅保留当前方案状态，不作历史原始快照")
def macro(kind,start,as_of,curve="all",country="中国",min_importance=1):
    from .vendor import a_stock_macro as v
    _bounds(start,as_of)
    if kind not in MACRO_TYPES:raise ValueError("未知宏观数据类型")
    if kind=="pmi":
        if as_of!=_now().astimezone(CN).date():raise ValueError("PMI最新快照须用当前中国日期")
        row=v.nbs_pmi()
        if not row.get("period") or row["period"]>str(as_of)[:7]:raise ValueError("PMI月份无效")
        return _envelope(kind,start,as_of,[row],row["source_url"],"current_snapshot")
    if kind=="social-financing":
        if start.year!=as_of.year:raise ValueError("社融工作簿按年查询，请选择同一年")
        frame=v.pboc_social_financing(start.year)
        rows=[r for r in _rows(frame) if str(start)[:7]<=r["month"]<=str(as_of)[:7]]
        if len({r["month"] for r in rows})!=len(rows):raise ValueError("社融月份重复")
        return _envelope(kind,start,as_of,rows,frame.attrs["source_url"],warning="统计月不等于公布日期，现有工作簿可能修订；单位亿元")
    if kind=="yield-curve":frame=v.chinabond_yield_curve(str(start),str(as_of),curve)
    elif kind in ("repo-fr","repo-fdr"):frame=v.repo_fixing_rates(kind.split("-")[1].upper())
    elif kind=="lpr":frame=v.lpr_history()
    else:frame=v.macro_calendar(str(start),str(as_of),country=country or None,min_importance=min_importance)
    rows=_rows(frame);field="time" if kind=="calendar" else "date"
    if any(not r.get(field) for r in rows):raise ValueError("宏观数据缺少日期")
    url=rows[0]["source_url"] if rows else None
    rows=[r for r in rows if str(start)<=r[field][:10]<=str(as_of)]
    return _envelope(kind,start,as_of,rows,url,warning="当前来源历史重建，可能含事后修订；利率单位百分数")
