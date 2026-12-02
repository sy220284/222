# SPDX-License-Identifier: MIT
# Port of Vibe-Research@bc2923981ea675d8310e59f2f0f07f1973fac7e9 fetch_financials.py: abstract fields, period parsing and completeness.
from math import isfinite
from datetime import date
REQUIRED_FIELDS=("revenue_cum","net_profit_parent_cum","net_profit_deducted_cum")
ABSTRACT_FIELDS={
    "营业总收入":("revenue_cum","元"),
    "归母净利润":("net_profit_parent_cum","元"),
    "扣非净利润":("net_profit_deducted_cum","元"),
    "基本每股收益":("eps_basic_cum","元/股"),
}
def fmt_period(p):
    p=str(p)
    return f"{p[:4]}-{p[4:6]}-{p[6:8]}" if len(p)==8 and p.isdigit() else p

def abstract_rows(df, published, periods):
    """Source data adapter: retain only independently dated periods."""
    if "指标" not in df.columns:raise ValueError("新浪财务摘要缺少指标列")
    cols=sorted([c for c in df.columns if str(c)[:2]=="20" and len(str(c))==8 and str(c).isdigit() and fmt_period(c) in published],key=str,reverse=True)[:periods]
    if not cols:raise ValueError("无可匹配披露日期的新浪财务摘要报告期")
    seen=set();rows=[]
    for _,row in df.iterrows():
        name=str(row["指标"])
        if name not in ABSTRACT_FIELDS:continue
        if name in seen:raise ValueError("新浪财务摘要指标重复:"+name)
        seen.add(name);field,unit=ABSTRACT_FIELDS[name]
        for c in cols:
            v=row[c];p=fmt_period(c)
            if str(v).strip() in ("","--","-","None","nan","NaN","<NA>"):continue
            if isinstance(v,bool):raise ValueError("财务数值无效")
            try:val=float(str(v).replace(",",""))
            except (ValueError,TypeError) as exc:raise ValueError("财务数值格式未核实:"+name) from exc
            if not isfinite(val):raise ValueError("财务数值非有限")
            rows.append({"field":field,"value":val,"unit":unit,"period":p,"published_date":published[p],"source":"AKShare:stock_financial_abstract"})
    if not rows:raise ValueError("新浪财务摘要未解析出目标指标")
    return rows,[fmt_period(c) for c in cols]

def completeness(res,periods,required_periods):
    if len(periods)<required_periods:
        res["missing"].append({"field":"*","period":f"仅 {len(periods)} 期 < 要求 {required_periods} 期","reason":"报告期数不足,不得拼凑 TTM / 同比序列"})
    have={(e["field"],e["period"]) for e in res["evidence"]}
    for field in REQUIRED_FIELDS:
        for p in periods[:required_periods]:
            if (field,p) not in have:res["missing"].append({"field":field,"period":p})
