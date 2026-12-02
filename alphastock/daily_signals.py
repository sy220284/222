"""One causal daily condition panel shared by screening, research and backtesting."""
from .analysis import sma,ema,rsi,atr
from .domain import Series

UPSTREAM="shy3130/tick-stock-panel@a8d1ae58a5e36ed7e6519ef74d93e280678d6a7f"

def evaluate(series,conditions):
    import polars as pl
    from .vendor.tsp_daily_overlay import validate_conditions,build_overlay_expr
    validate_conditions(conditions)
    if not series or len({s.ticker for s in series})!=len(series):
        raise ValueError("证券池为空或重复")
    if any(s.basis!="hfq" or s.missing_suspended_sessions for s in series):
        raise ValueError("日线历史信号要求后复权及完整停牌日期覆盖")
    frames=[]
    for s in series:
        bars=s.bars
        close=[b.close for b in bars]; volume=[b.volume for b in bars]
        data={"symbol":[s.ticker]*len(bars),"day":[b.day.isoformat() for b in bars],
              **{k:[getattr(b,k) for b in bars] for k in ("open","high","low","close","volume","amount")},
              "suspended":[b.suspended for b in bars],
              "prev_close":[None]+close[:-1],
              "change_pct":[None]+[100*(b/a-1) for a,b in zip(close,close[1:])],
              "amplitude":[None]+[100*(b.high-b.low)/a.close for a,b in zip(bars,bars[1:])],
              "atr_14":atr(bars)}
        for n in (5,10,20,30,60):
            data[f"ma{n}"]=sma(close,n);data[f"ema{n}"]=ema(close,n)
        for n in (6,14,24):data[f"rsi_{n}"]=rsi(close,n)
        for n in (5,10):data[f"vol_ma{n}"]=sma(volume,n)
        dif=[a-b if a is not None and b is not None else None for a,b in zip(ema(close,12),ema(close,26))]
        dea=ema(dif,9)
        data.update(macd_dif=dif,macd_dea=dea,macd_hist=[2*(a-b) if b is not None else None for a,b in zip(dif,dea)])
        from .vendor.tsp_daily_overlay import FIELDS
        frames.append(pl.DataFrame(data,schema_overrides={k:pl.Float64 for k in FIELDS}))
    panel=pl.concat(frames).sort(["symbol","day"])
    expression=build_overlay_expr(conditions)
    # Screening is fail-closed; an unavailable decision must never become a sell target.
    out=(panel.with_columns(expression.alias("condition_result"))
         .with_columns(pl.when(pl.col("suspended")==False).then(pl.col("condition_result"))
                       .otherwise(None).alias("target"))
         .select("symbol","day","condition_result","target",
                 pl.col("target").fill_null(False).alias("matched")))
    return {"algorithm":UPSTREAM,"basis":"hfq","conditions":conditions,"rows":out.to_dicts(),
            "price_change_unit":"percent","signal_time":"completed_session_close",
            "limitations":["仅移植日线数值条件编译；指标沿用222已审查口径","偏移按该证券已记录交易日行","缺失条件值或停牌状态未明确为交易时，target为空；不入选且不产生新仓位决策"]}

def targets(series,conditions):
    from datetime import date
    rows=evaluate([series],conditions)["rows"]
    return {date.fromisoformat(row["day"]):int(row["target"]) for row in rows if row["target"] is not None}
