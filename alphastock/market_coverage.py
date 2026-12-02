"""Full roster/package comparisons on the exact predeclared model dates.

Vendor roster denominator is SH/SZ only; BJ remains unknown independently.
This audits market coverage and survivorship, not model-wide training coverage.
"""
from datetime import date
from .domain import symbol
from .p1data import coverage
from .p5_validation import digest

def audit(snapshots,roster_end,lifecycle):
    if not snapshots:raise ValueError("历史覆盖快照为空")
    days=[r["as_of"] for r,p in snapshots]
    if days!=sorted(set(days)) or roster_end["as_of"]<days[-1]:raise ValueError("审计日期顺序错误")
    final={symbol(r["symbol"]) for r in roster_end["rows"]}
    last={};ever_trading=set();by=[]
    for roster,package in snapshots:
        current={symbol(r["symbol"]) for r in roster["rows"]}
        if len(current)!=len(roster["rows"]) or roster["source"]!="BaoStock:query_all_stock" or package["source"]!="TDX daily package via a-stock-data":
            raise ValueError("审计供应商或证券唯一性错误")
        priced={r["symbol"] for r in package["rows"] if r["status"]=="priced"}
        if len({r["symbol"] for r in package["rows"]})!=len(package["rows"]):raise ValueError("盘后包重复证券")
        c=coverage(roster,package)["markets"]
        for r in roster["rows"]:
            t=r["symbol"];last[t]={"last_seen":roster["as_of"],"priced":t in priced}
            if r["trading"]:ever_trading.add(t)
        by.append({"day":roster["as_of"],"markets":c,"roster_digest":digest(roster),"package_digest":digest(package)})
    historical_only=sorted(set(last)-final);confirmed=[];unknown=[];not_delisted=[]
    for t in historical_only:
        r=lifecycle(t)
        if r["symbol"]!=t or r["source"]!="BaoStock:query_stock_basic":raise ValueError("生命周期来源错误")
        d=r["delist_date"]
        if d and date.fromisoformat(d)<=date.fromisoformat(roster_end["as_of"]):
            if d<last[t]["last_seen"]:raise ValueError("历史在市名录与退市日期冲突："+t)
            confirmed.append({"ticker":t,"delist_date":d,**last[t],"lifecycle_digest":digest(r)})
        elif d:not_delisted.append({"ticker":t,"delist_date":d,**last[t]})
        else:unknown.append({"ticker":t,**last[t],"status":r.get("status")})
    summary={}
    for market in ("SH","SZ","BJ"):
        entries=[r["markets"][market] for r in by]
        expected=[e["expected_trading"] for e in entries]
        denominator=sum(expected) if all(v is not None for v in expected) else None
        matched=sum(e["matched"] for e in entries) if denominator is not None else None
        summary[market]={"expected_trading_observations":denominator,
                         "matched":matched,"coverage":matched/denominator if denominator else None,
                         "priced_observations":sum(e["observed_priced"] for e in entries),
                         "minimum_daily_coverage":min(e["coverage"] for e in entries) if all(e["coverage"] is not None for e in entries) else None}
    return {"scope":"固定历史决策日沪深供应商全名录与通达信盘后包交叉核验；北交所无独立历史名录分母",
            "snapshot_count":len(by),"union_symbols":len(last),"ever_trading_symbols":len(ever_trading),"last_roster_count":len(final),
            "historical_only_count":len(historical_only),"confirmed_delisted":confirmed,
            "not_delisted_by_end":not_delisted,"unknown_lifecycle":unknown,
            "confirmed_delisted_last_seen_priced":sum(x["priced"] for x in confirmed),
            "summary":summary,"snapshots":by,"final_roster_digest":digest(roster_end),
            "full_market_model_coverage_proven":False,"production_allowed":False}
