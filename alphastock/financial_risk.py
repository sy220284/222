"""Statement-backed financial quality metrics, never inferred missing accounts."""
from datetime import date,datetime,timezone
from math import isfinite
from .domain import symbol
from .providers import _completed,_ak,_date
from .evidence import canonical
from hashlib import sha256

BALANCE={"total_assets":"TOTAL_ASSETS","liabilities":"TOTAL_LIABILITIES",
         "equity":"TOTAL_EQUITY","cash":"MONETARYFUNDS","receivables":"ACCOUNTS_RECE",
         "inventory":"INVENTORY","goodwill":"GOODWILL",
         "current_assets":"TOTAL_CURRENT_ASSETS","current_liabilities":"TOTAL_CURRENT_LIAB"}
SOURCE="AKShare:Eastmoney consolidated balance sheet + BaoStock disclosure dates + CNINFO filing index"

def _value(v):
    if v is None or str(v).strip() in ("","--","-","nan","NaN","None","<NA>"):return None
    if isinstance(v,bool):raise ValueError("财务数值为布尔")
    x=float(v)
    if not isfinite(x):raise ValueError("财务数值非有限")
    return x

def _ratio(a,b):
    return a/b if a is not None and b is not None and b>0 else None

def _change(a,b):
    v=_ratio(a,b)
    return v-1 if v is not None else None

def _filing(rows,period,as_of):
    d=date.fromisoformat(period)
    suffix={3:"第一季度报告",6:"半年度报告",9:"第三季度报告",12:"年度报告"}[d.month]
    candidates=[r for r in rows if period<=r["day"]<=as_of and str(d.year)+"年"+suffix in r["title"]
                and not any(x in r["title"] for x in ("摘要","英文","更正","修订","取消")) and r.get("url")]
    return min(candidates,key=lambda r:r["day"]) if candidates else None

def calculate_risk(ticker,as_of,period,balance_rows,reports,filings):
    ticker=symbol(ticker);as_of=str(as_of);period=str(period)
    if reports["symbol"]!=ticker or reports["as_of"]!=as_of:
        raise ValueError("财务披露来源身份不一致")
    selected={}
    for row in reports["rows"]:
        d,pub=row["report_period"],row["published_date"]
        if not d<=pub<=as_of:raise ValueError("财务披露日期越界")
        key=(row["family"],d)
        if key not in selected or pub>selected[key]["published_date"]:selected[key]=row
    d=date.fromisoformat(period)
    if (d.month,d.day) not in ((3,31),(6,30),(9,30),(12,31)) or period>as_of:
        raise ValueError("需要合法的季末财务报告期")
    previous=str(d.replace(year=d.year-1))
    by={}
    for row in balance_rows:
        if _date(row["REPORT_DATE"]).isoformat() not in (period,previous):continue
        if str(row.get("SECUCODE","")).upper()!=ticker and str(row.get("SECURITY_CODE","")).zfill(6)!=ticker[:6]:
            raise ValueError("资产负债表证券标识不一致")
        if row.get("SECUCODE") and str(row["SECUCODE"]).upper()!=ticker:
            raise ValueError("资产负债表交易所冲突")
        key=_date(row["REPORT_DATE"]).isoformat()
        if key in by:raise ValueError("供应商资产负债表报告期重复，无法选择历史版本")
        by[key]=row
    if period not in by:raise ValueError("指定报告期缺少资产负债表")
    rows=[];snapshots={}
    for p in (period,previous):
        source=by.get(p);dated=selected.get(("balance",p));filing=_filing(filings,p,as_of)
        if source is None or dated is None or filing is None:
            if p==period:raise ValueError("缺少独立披露日期或原报告公告")
            continue
        known=max(dated["published_date"],filing["day"])
        notice=source.get("NOTICE_DATE")
        if notice is not None and str(notice) not in ("","NaT","nan","None"):
            reported=str(_date(notice))
            if not p<=reported<=as_of:raise ValueError("供应商资产负债表公告日期越界")
            known=max(known,reported)
        values={key:_value(source.get(field)) for key,field in BALANCE.items()}
        if values["total_assets"] is None or values["total_assets"]<=0:
            raise ValueError("资产负债表总资产缺失或无效")
        for key,value in values.items():
            item={"symbol":ticker,"period":p,"published_date":known,"field":key,"provider_field":BALANCE[key],
                  "value":value,"unit":"CNY","source":SOURCE,"filing_url":filing["url"],
                  "filing_published_date":filing["day"],"baostock_published_date":dated["published_date"]}
            item["evidence_id"]=sha256(canonical(item).encode()).hexdigest()
            rows.append(item)
        snapshots[p]=values
    cur=snapshots[period];prev=snapshots.get(previous,{})
    profit=selected.get(("profit",period),{}).get("values",{})
    profit_prev=selected.get(("profit",previous),{}).get("values",{})
    cash_flow=selected.get(("cash_flow",period),{}).get("values",{})
    dupont=selected.get(("dupont",period),{}).get("values",{})
    revenue=_value(profit.get("MBRevenue"));prior_revenue=_value(profit_prev.get("MBRevenue"))
    # BaoStock reports ratios on its own documented scale; preserve original values.
    metrics={"goodwill_assets":_ratio(cur["goodwill"],cur["total_assets"]),
             "goodwill_equity":_ratio(cur["goodwill"],cur["equity"]),
             "receivables_assets":_ratio(cur["receivables"],cur["total_assets"]),
             "receivables_yoy":_change(cur["receivables"],prev.get("receivables")),
             "inventory_yoy":_change(cur["inventory"],prev.get("inventory")),
             "revenue_yoy":_change(revenue,prior_revenue),
             "liabilities_assets":_ratio(cur["liabilities"],cur["total_assets"]),
             "current_ratio":_ratio(cur["current_assets"],cur["current_liabilities"]),
             "cash_current_liabilities":_ratio(cur["cash"],cur["current_liabilities"]),
             "receivables_revenue_cumulative":_ratio(cur["receivables"],revenue),
             "operating_cashflow_net_profit_provider":_value(cash_flow.get("CFOToNP")),
             "operating_cashflow_revenue_provider":_value(cash_flow.get("CFOToOR")),
             "roe_provider":_value(dupont.get("dupontROE"))}
    metrics["receivables_growth_minus_revenue_growth"]=(metrics["receivables_yoy"]-metrics["revenue_yoy"]
        if metrics["receivables_yoy"] is not None and metrics["revenue_yoy"] is not None else None)
    missing=[k for k,v in metrics.items() if v is None]
    # No universal thresholds or risk labels across banking/industrial sectors.
    families=[r for (family,p),r in selected.items() if p in (period,previous) and family in ("profit","cash_flow","dupont")]
    return {"symbol":ticker,"as_of":as_of,"period":period,"comparison_period":previous,
            "source":SOURCE,"quality":"historical_reconstructed","pit_is_exact":False,
            "rows":rows,"raw_ratio_evidence":families,"metrics":metrics,"missing":missing,
            "status":"partial" if missing else "available",
            "limitations":["资产负债表金额为供应商当前回填；披露日期及公告标题独立核对，原始历史财报版本未逐字段证明。",
                           "应收账款为报表单项，不与应收票据、应收款项融资混合；空值不解释为零。",
                           "行业不同，比例高低仅为研究线索；累计收入分母不是TTM，供应商杜邦/现金流比率保留原口径。"]}

def financial_risk(ticker,as_of,period=None,ak=None,bs=None):
    from .financials import financials
    from .marketdata import announcements
    _completed(as_of);ticker=symbol(ticker);ak=ak or _ak()
    if ticker.endswith(".BJ"):raise ValueError("独立披露日来源尚不覆盖北交所")
    if period is not None:
        p=date.fromisoformat(period)
        if p>as_of or as_of.year-p.year>6:raise ValueError("指定报告期超出八年可验证范围")
    years=3 if period is None else max(3,as_of.year-p.year+2)
    reports=financials(ticker,as_of,years,bs=bs)
    periods={r["report_period"] for r in reports["rows"] if r["family"]=="balance"}
    if not periods:raise ValueError("没有独立披露日")
    target=max(periods) if period is None else period
    if target not in periods:raise ValueError("指定报告期尚未披露或独立来源缺失")
    prior=date.fromisoformat(target).replace(year=date.fromisoformat(target).year-1)
    filings=announcements(ticker,prior,as_of,ak)["rows"]
    code,ex=ticker.split(".")
    frame=ak.stock_balance_sheet_by_report_em(symbol=ex+code)
    if frame.empty or not {"REPORT_DATE","TOTAL_ASSETS"}<=set(frame.columns):
        raise ValueError("资产负债表源缺少目标字段")
    result=calculate_risk(ticker,as_of,target,frame.to_dict("records"),reports,filings)
    return {**result,"observed_at":datetime.now(timezone.utc).isoformat()}
