"""Predeclared real dated SSE50 sample; no current-roster substitution."""
from datetime import date
from tempfile import TemporaryDirectory
import json
import baostock as bs
from alphastock.universe import baostock_members
from alphastock.data import baostock_series
from alphastock.factor_lab import research
from alphastock.model_tournament import tournament
from alphastock.model_registry import register,admission

start=date(2021,1,1)
bounds=(date(2022,12,30),date(2023,12,29),date(2025,12,31),date(2026,11,30))
def calendar(a,b):
    login=bs.login()
    if login.error_code!="0":raise RuntimeError(login.error_msg)
    try:
        rs=bs.query_trade_dates(start_date=str(a),end_date=str(b))
        if rs.error_code!="0":raise RuntimeError(rs.error_msg)
        rows=[]
        while rs.next():
            r=dict(zip(rs.fields,rs.get_row_data(),strict=True))
            if r["is_trading_day"]=="1":rows.append(date.fromisoformat(r["calendar_date"]))
        if rs.error_code!="0":raise RuntimeError(rs.error_msg)
        return rows
    finally:bs.logout()
sessions=calendar(start,bounds[-1])
windows=[(date(2022,1,1),bounds[0]),(date(2023,1,1),bounds[1]),
         (date(2024,1,1),bounds[2]),(date(2026,1,1),bounds[3])]
dates=[]
for a,b in windows:
    days=[d for d in sessions if a<=d<=b][:-5]
    if len(days)<24:raise RuntimeError("真实交易日历覆盖不足")
    dates.extend(days[i*(len(days)-1)//11] for i in range(12))
snapshots=[baostock_members("000016.SH",d) for d in dates]
symbols=sorted(set().union(*(set(s["members"]) for s in snapshots)))
u=[baostock_series(t,"hfq",start,bounds[-1]) for t in symbols]
with TemporaryDirectory() as root:
    model,report=tournament(u,5,*bounds,snapshots=snapshots,coverage_min=.9)
    ident=register(root,model,report)
    factors=research(u,bounds[0],bounds[1],bounds[-1],budget=40,snapshots=snapshots,coverage_min=.9)
    print(json.dumps({"model_id":ident,"index":"000016.SH","symbols":len(symbols),
                      "bars":sum(len(s.bars) for s in u),"snapshots":len(snapshots),
                      "split":report["split"],"coverage":report["coverage"],
                      "selection":report["selection"],"test":report["test"],
                      "admission":admission(report),"factors":factors,
                      "cost_benchmark":"unverified: requires paired execution evidence, historical limit bands and corporate actions"},ensure_ascii=False))
