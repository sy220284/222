"""Fundamental, industry and macro research providers."""
from datetime import date,timedelta

ACTIONS=frozenset(["corporate-events","macro-data","ipo-calendar","valuation-calc","financial-analysis","financial-risk","industry-events","financial-reconstruction","sina-flow","industry-chain","historical-industry","sector-rotation","rotation"])

def execute(workspace,name,args):
    if name not in ACTIONS:raise ValueError("未知领域操作")
    a=dict(args);basis=a.pop("basis","hfq")
    if name in ("corporate-events","macro-data"):
        from .upstream_research import corporate,macro
        start=date.fromisoformat(a["start"]);d=date.fromisoformat(a["as_of"])
        if name=="corporate-events":return corporate(a["kind"],a["ticker"],start,d,a.get("detail",False))
        return macro(a["kind"],start,d,a.get("curve","all"),a.get("country","中国"),a.get("min_importance",1))
    if name=="ipo-calendar":
        from .upstream_research import ipo_schedule
        return ipo_schedule(a.get("limit",100))
    if name=="valuation-calc":
        from .financial_analysis import calculate
        return calculate(a["function"],a["arguments"])
    if name=="financial-analysis":
        from .financial_analysis import financial_analysis
        return financial_analysis(a["ticker"],date.fromisoformat(a["as_of"]),a.get("years",3))
    if name=="financial-risk":
        from .financial_risk import financial_risk
        return financial_risk(a["ticker"],date.fromisoformat(a["as_of"]),a.get("period"))
    if name=="industry-events":
        from .industry_events import industry_events
        return industry_events(a["ticker"],date.fromisoformat(a["start"]),date.fromisoformat(a["as_of"]))
    if name in ("financial-reconstruction","sina-flow","industry-chain","historical-industry"):
        from .financials import financials,sina_flow
        from .industry_chain import segment_graph,historical_industry
        d=date.fromisoformat(a["as_of"]);t=a["ticker"]
        if name=="financial-reconstruction":return financials(t,d,a.get("years",2))
        if name=="sina-flow":return sina_flow(t,date.fromisoformat(a["start"]),d)
        if name=="historical-industry":return historical_industry(t,d)
        return segment_graph(t,d)
    if name=="sector-rotation":
        from .benchmarks import tencent_sector_index
        from .events import rotation
        d=date.fromisoformat(a["as_of"]);start=date.fromisoformat(a["start"])
        ticks=a.get("tickers",["000932.SH","000933.SH","000934.SH"])
        if not 2<=len(ticks)<=9 or len(set(ticks))!=len(ticks):raise ValueError("选择2—9个不同的行业指数")
        ss=[tencent_sector_index(t,start,d) for t in ticks]
        return rotation({s.ticker:[{"day":str(b.day),"close":b.close} for b in s.bars] for s in ss},str(d))
    if name=="rotation":
        from .events import rotation
        return rotation(a["sectors"],a["as_of"])
    raise RuntimeError("领域操作缺少实现")
