"""Connect upstream completed-minute VWAP features to the A-share simulator."""
from datetime import time,date,datetime
from math import isfinite
from itertools import groupby

from .minute import Order, clock, execution_inputs, replay

REVISION = "a8d1ae58a5e36ed7e6519ef74d93e280678d6a7f"
UP = "signal_intraday_avg_cross_up"
DOWN = "signal_intraday_avg_cross_down"


def run(payload):
    if "optimization" in payload:
        from .minute_optimization import optimize
        return optimize(payload)
    strategy = payload["strategy"]
    if not isinstance(strategy, dict):
        raise ValueError("分钟策略须为对象")
    configured = bool(strategy.keys() & {"buy_conditions", "sell_conditions", "buy_rank", "buy_daily_conditions"})
    allowed = {"quantity", "buy_conditions", "sell_conditions", "buy_rank", "buy_daily_conditions"} if configured else {
        "quantity", "buy_signal", "sell_signal"}
    if strategy.keys() - allowed:
        raise ValueError("分钟策略字段无效，预设信号和条件模式须分别使用")
    quantity = strategy.get("quantity")
    if type(quantity) is not int or quantity < 1:
        raise ValueError("分钟策略必须指定正整数委托股数")
    buy_signal = strategy.get("buy_signal", UP)
    sell_signal = strategy.get("sell_signal")
    if buy_signal not in (None, UP, DOWN) or sell_signal not in (None, UP, DOWN):
        raise ValueError("分钟策略仅支持上穿或下穿分时均价")
    if not configured and buy_signal == sell_signal:
        raise ValueError("买卖信号必须不同，至少启用一侧")

    bars, actions, parameters = execution_inputs(payload)
    if not bars:
        raise ValueError("分钟策略需要已完成的原始行情")
    if any((clock(b.end) - clock(b.start)).total_seconds() != 60
           or clock(b.end).second or clock(b.end).microsecond for b in bars):
        raise ValueError("上游分时信号需要对齐整分钟的一分钟行情")
    bars.sort(key=lambda b: (b.ticker, clock(b.end)))
    if len({(b.ticker, clock(b.end)) for b in bars}) != len(bars):
        raise ValueError("证券分钟记录重复")
    for (ticker, day), session in groupby(bars, key=lambda b: (b.ticker, clock(b.end).date())):
        previous_end = time(9, 30)
        for bar in session:
            start = clock(bar.start).time()
            if start != previous_end and (previous_end, start) != (time(11, 30), time(13)):
                raise ValueError(f"{ticker} {day} 缺少开盘或连续分钟，不能计算日内累计均价")
            previous_end = clock(bar.end).time()
    references = _previous_closes(payload.get("previous_closes", []),bars)
    from .minute_daily_gate import evaluate_gate
    daily_filter=evaluate_gate(bars,strategy,payload.get("daily_history"))
    if configured:
        hits, orders, screening = _configured_orders(bars, strategy, quantity,references,daily_filter)
        settings = dict(strategy)
    else:
        hits, orders = _orders(bars, buy_signal, sell_signal, quantity)
        settings = {"buy_signal": buy_signal, "sell_signal": sell_signal, "quantity": quantity}
    result = replay(bars, orders, actions=actions, **parameters)
    return {
        **result,
        "strategy": {**settings,
                     "upstream": "shy3130/tick-stock-panel@" + REVISION,
                     "execution": "每股每交易日每方向取首次命中，信号完成后才提交委托"},
        "signals": hits,
        "input_rows": len(bars),
        **({"previous_closes":payload["previous_closes"]} if references else {}),
        **({"screening": screening} if configured else {}),
        **({"daily_filter": list(daily_filter.values())} if daily_filter is not None else {}),
    }


def _previous_closes(rows,bars):
    if not isinstance(rows,list):
        raise ValueError("昨收证据须为数组")
    sessions={(b.ticker,clock(b.end).date()) for b in bars}
    out={}
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"symbol","trade_date","reference","known_at","source"}:
            raise ValueError("昨收证据需要证券、交易日、当日原始价参考、已知时点和来源")
        ticker=row["symbol"];day=date.fromisoformat(row["trade_date"])
        known=clock(datetime.fromisoformat(row["known_at"]))
        key=(ticker,day);value=row["reference"]
        if (key not in sessions or key in out or type(value) not in (int,float) or not isfinite(value)
                or value<=0 or known.date()>day or (known.date()==day and known.time()>time(9,30))
                or not isinstance(row["source"],str) or not row["source"].strip()):
            raise ValueError("昨收证据缺失、重复、无效或在开盘后才可知")
        out[key]=value
    return out

def _feature_frame(bars,references=None):
    try:
        import polars as pl
    except ModuleNotFoundError as exc:
        if exc.name != "polars":
            raise
        raise ValueError("分钟策略需要安装 alphastock-222[intraday]") from exc
    from .vendor.tsp_intraday_features import build_feature_frame

    frame = pl.DataFrame([
        {"symbol": b.ticker, "datetime": clock(b.end).replace(tzinfo=None),
         "open": b.open, "high": b.high, "low": b.low, "close": b.close,
         # Upstream accepts lots. The common execution contract uses shares.
         "volume": b.volume / 100, "amount": b.amount}
        for b in bars
    ])
    # The upstream function maps symbol to one reference; partition by session date.
    if references:
        parts=[]
        for (day,),daily in frame.with_columns(pl.col("datetime").dt.date().alias("trade_date")).group_by("trade_date"):
            prev={ticker:value for (ticker,d),value in references.items() if d==day}
            parts.append(build_feature_frame(daily,prev_close=prev))
        features=pl.concat(parts).sort(["symbol","datetime"])
    else:
        features = build_feature_frame(frame)
    if features.height != len(bars):
        raise ValueError("分时特征和原始分钟数量不一致")
    return features


def _features(bars,references=None):
    return _feature_frame(bars,references).iter_rows(named=True)


def _aligned(bars, rows):
    for bar, row in zip(bars, rows, strict=True):
        if row["symbol"] != bar.ticker or row["datetime"] != clock(bar.end).replace(tzinfo=None):
            raise ValueError("分时特征与原始分钟无法对齐")
        yield bar, row


def _edge_rows(bars,rules,references=None):
    """Reuse upstream expression compiler and rising edges on verified contiguous bars."""
    import polars as pl
    from .vendor.tsp_intraday_signals import build_intraday_expressions,apply_intraday_edges
    frame=_feature_frame(bars,references)
    segments=[];valid=[];segment=0;previous=None
    for bar,row in _aligned(bars,frame.iter_rows(named=True)):
        usable=not bar.suspended and bool(bar.volume)
        adjacent=previous is not None and previous.ticker==bar.ticker and clock(previous.end)==clock(bar.start)
        if not adjacent or not usable:segment+=1
        segments.append(segment);valid.append(usable)
        previous=bar if usable else None
    frame=frame.with_columns(pl.Series("edge_segment",segments),pl.Series("edge_usable",valid)).filter(pl.col("edge_usable"))
    definitions=[{"id":side,"timeframe":"intraday","conditions":rule} for side,rule in rules.items() if rule]
    exprs=build_intraday_expressions(definitions)
    if len(exprs)!=len(definitions):raise ValueError("盘中信号编译不完整")
    evaluated=apply_intraday_edges(frame,exprs)
    lookup={(b.ticker,clock(b.end).replace(tzinfo=None)):b for b in bars}
    for row in evaluated.iter_rows(named=True):
        yield lookup[row["symbol"],row["datetime"]],row

def _configured_orders(bars, strategy, quantity,references=None,daily_filter=None):
    from .intraday_rules import conditions, ranking
    raw_rules={side:strategy.get(f"{side}_conditions",[]) for side in ("buy","sell")}
    rules={side:conditions(rule) for side,rule in raw_rules.items()}
    rank=ranking(strategy.get("buy_rank"))
    needs_reference=any(left=="pct_vs_prev_close" or right=="pct_vs_prev_close" for rule in rules.values() for left,_,right in rule) or bool(rank and rank[0]=="pct_vs_prev_close")
    if needs_reference and {(b.ticker,clock(b.end).date()) for b in bars} - set(references or {}):
        raise ValueError("昨收条件需要每个证券交易日的明确开盘前参考价证据")
    if not any(rules.values()) or (rank and not rules["buy"]):
        raise ValueError("至少配置一侧条件，买入排名需要买入条件")
    candidates=[]
    for bar,row in _edge_rows(bars,raw_rules,references):
        for side,rule in rules.items():
            if rule and row["csgi_"+side]:
                candidates.append((clock(bar.end),side,bar,row))

    emitted = set()
    hits, orders, screening = [], [], []
    candidates.sort(key=lambda c: (c[0], c[1], c[2].ticker))
    for (end, side), group in groupby(candidates, key=lambda c: (c[0], c[1])):
        batch = list(group)
        eligible = [c for c in batch if (c[2].ticker, end.date(), side) not in emitted
                    and (side!="buy" or daily_filter is None or daily_filter[c[2].ticker,end.date()]["matched"] is True)]
        selection_rule = rank if side == "buy" else None
        if selection_rule:
            field, direction, limit = selection_rule
            direction_sign = 1 if direction == "asc" else -1
            eligible = sorted((c for c in eligible if c[3][field] is not None),
                              key=lambda c: (direction_sign * c[3][field], c[2].ticker))[:limit]
        selected = {c[2].ticker for c in eligible}
        for _, _, bar, row in batch:
            rank_value = row[selection_rule[0]] if selection_rule else None
            if bar.ticker in selected:
                status = "selected"
            elif (bar.ticker, end.date(), side) in emitted:
                status = "already_submitted"
            elif side=="buy" and daily_filter is not None and daily_filter[bar.ticker,end.date()]["matched"] is not True:
                status = "daily_filter_"+daily_filter[bar.ticker,end.date()]["status"]
            elif rank_value is None:
                status = "missing_rank_feature"
            else:
                status = "rank_limit"
            screening.append({"symbol": bar.ticker, "known_at": end.isoformat(), "side": side,
                              "status": status, "rank_value": rank_value})
        for priority, (_, _, bar, row) in enumerate(eligible):
            emitted.add((bar.ticker, end.date(), side))
            ident = f"{bar.ticker}:{end.date()}:{side}"
            orders.append(Order(ident, bar.ticker, end, side, quantity,
                                priority=priority if selection_rule else 0))
            hits.append({"order_id": ident, "symbol": bar.ticker, "signal": f"{side}_conditions",
                         "side": side, "known_at": end.isoformat(), "price": row["price"],
                         "vwap": row["vwap"], "source": bar.source,
                         "rank": priority + 1 if selection_rule else None,
                         "rank_value": row[selection_rule[0]] if selection_rule else None})
    return hits, orders, screening


def _orders(bars, buy_signal, sell_signal, quantity):
    hits,orders=[],[]
    emitted=set()
    signals={side:signal for side,signal in (("buy",buy_signal),("sell",sell_signal)) if signal}
    rules={side:[{"left":"price","op":"cross_up" if signal==UP else "cross_down","right":"field:vwap"}] for side,signal in signals.items()}
    for bar,row in _edge_rows(bars,rules):
        end=clock(bar.end)
        for side,signal in signals.items():
            if not row["csgi_"+side]:continue
            key=(bar.ticker,end.date(),side)
            if key in emitted:continue
            emitted.add(key)
            ident=f"{bar.ticker}:{end.date()}:{side}"
            orders.append(Order(ident,bar.ticker,end,side,quantity))
            hits.append({"order_id":ident,"symbol":bar.ticker,"signal":signal,"side":side,
                         "known_at":end.isoformat(),"price":row["price"],"vwap":row["vwap"],"source":bar.source})
    return hits,orders
