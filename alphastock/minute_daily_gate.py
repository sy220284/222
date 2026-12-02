"""Causal T-1 daily gate for minute replay and rolling optimization.

The source is tick-stock-panel minute_replay.py at a8d1ae58: only completed
prior-session daily data enters the intraday context. The local daily
condition compiler and immutable history contract are shared across callers.
"""
from datetime import date
from hashlib import sha256
from .minute import clock
from .series_store import restore
from .evidence import canonical,series_payload

def parse_history(history):
    if (not isinstance(history,dict) or set(history)!={"sessions","series","calendar_source"}
            or not isinstance(history["sessions"],list) or not isinstance(history["series"],list)
            or not isinstance(history["calendar_source"],str) or not history["calendar_source"].strip()):
        raise ValueError("日线筛选需要明确交易日历及冻结后复权行情")
    sessions=[date.fromisoformat(d) for d in history["sessions"]]
    if not sessions or sessions!=sorted(set(sessions)):
        raise ValueError("日线筛选交易日历必须严格递增")
    index={d:i for i,d in enumerate(sessions)}
    series={}
    for row in history["series"]:
        source=restore(row)
        if source.ticker in series or source.asset_type!="stock" or source.basis!="hfq":
            raise ValueError("日线筛选须使用唯一证券的股票后复权行情")
        if source.missing_suspended_sessions or source.bars[-1].day!=source.as_of:
            raise ValueError("日线筛选需要完整历史和明确截止日期")
        days=[b.day for b in source.bars]
        if any(d not in index for d in days) or days!=sessions[index[days[0]]:index[days[-1]]+1]:
            raise ValueError("日线筛选历史存在未解释的交易日缺口")
        series[source.ticker]=source
    return sessions,index,series

def frozen_window(history,days):
    sessions,index,series=parse_history(history)
    if not days or any(d not in index or index[d]==0 for d in days):
        raise ValueError("分钟交易日缺少明确的前一交易日")
    last=max(days);prior=sessions[index[last]-1]
    return {"sessions":list(map(str,sessions[:index[last]+1])),"calendar_source":history["calendar_source"],
            "series":[series_payload(s.prefix(min(s.as_of,prior))) for s in series.values() if s.bars[0].day<=prior]}

def evaluate_gate(bars,strategy,history):
    if "buy_daily_conditions" not in strategy:
        if history is not None:raise ValueError("日线历史仅用于明确配置的买入日线筛选")
        return None
    from .vendor.tsp_daily_overlay import validate_conditions
    from .daily_signals import evaluate
    conditions=strategy["buy_daily_conditions"]
    validate_conditions(conditions)
    if not strategy.get("buy_conditions"):
        raise ValueError("日线筛选必须与盘中买入条件共同使用")
    sessions,index,series=parse_history(history)
    minute_sessions=sorted({(b.ticker,clock(b.end).date()) for b in bars})
    if any(d not in index or index[d]==0 for _,d in minute_sessions):
        raise ValueError("分钟交易日缺少明确的前一交易日")
    previous={d:sessions[index[d]-1] for _,d in minute_sessions}
    latest=max(previous.values())
    prefixes=[s.prefix(min(s.as_of,latest)) for s in series.values() if s.bars[0].day<=latest]
    results={(row["symbol"],date.fromisoformat(row["day"])):row["target"]
             for row in evaluate(prefixes,conditions)["rows"]} if prefixes else {}
    out={}
    for ticker,day in minute_sessions:
        prior=previous[day];source=series.get(ticker);decision=results.get((ticker,prior))
        prefix_digest=None
        if source is not None and source.bars[0].day<=prior<=source.as_of:
            prefix_digest=sha256(canonical(series_payload(source.prefix(prior))).encode()).hexdigest()
        out[ticker,day]={"symbol":ticker,"trade_date":str(day),"daily_as_of":str(prior),
                         "matched":decision,"status":"unknown" if decision is None else "matched" if decision else "unmatched",
                         "daily_digest":prefix_digest,"calendar_source":history["calendar_source"]}
    return out
