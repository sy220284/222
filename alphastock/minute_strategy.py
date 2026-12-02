"""Connect upstream completed-minute VWAP features to the A-share simulator."""
from datetime import time
from itertools import groupby

from .minute import Order, clock, execution_inputs, replay

REVISION = "a8d1ae58a5e36ed7e6519ef74d93e280678d6a7f"
UP = "signal_intraday_avg_cross_up"
DOWN = "signal_intraday_avg_cross_down"


def run(payload):
    strategy = payload["strategy"]
    if (not isinstance(strategy, dict)
            or set(strategy) - {"quantity", "buy_signal", "sell_signal"}):
        raise ValueError("分钟策略只接受 quantity、buy_signal 和 sell_signal")
    quantity = strategy.get("quantity")
    if type(quantity) is not int or quantity < 1:
        raise ValueError("分钟策略必须指定正整数委托股数")
    buy_signal = strategy.get("buy_signal", UP)
    sell_signal = strategy.get("sell_signal")
    if buy_signal not in (None, UP, DOWN) or sell_signal not in (None, UP, DOWN):
        raise ValueError("分钟策略仅支持上穿或下穿分时均价")
    if buy_signal == sell_signal:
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
    hits, orders = _orders(bars, buy_signal, sell_signal, quantity)
    result = replay(bars, orders, actions=actions, **parameters)
    return {
        **result,
        "strategy": {"buy_signal": buy_signal, "sell_signal": sell_signal, "quantity": quantity,
                     "upstream": "shy3130/tick-stock-panel@" + REVISION,
                     "execution": "每股每交易日每方向取首次命中，信号完成后才提交委托"},
        "signals": hits,
        "input_rows": len(bars),
    }


def _orders(bars, buy_signal, sell_signal, quantity):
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
    features = build_feature_frame(frame).select("symbol", "datetime", "price", "vwap")
    if features.height != len(bars):
        raise ValueError("分时特征和原始分钟数量不一致")

    hits, orders = [], []
    previous = None
    emitted = set()
    sides = {signal: side for signal, side in ((buy_signal, "buy"), (sell_signal, "sell")) if signal}
    for bar, row in zip(bars, features.iter_rows(named=True), strict=True):
        end = clock(bar.end)
        if row["symbol"] != bar.ticker or row["datetime"] != end.replace(tzinfo=None):
            raise ValueError("分时特征与原始分钟无法对齐")
        if bar.suspended or not bar.volume or row["vwap"] is None:
            previous = None
            continue
        delta = row["price"] - row["vwap"]
        crossing = None
        if previous and previous[0] == bar.ticker and previous[1] == clock(bar.start):
            before = previous[2]
            if before <= 0 < delta:
                crossing = UP
            elif before >= 0 > delta:
                crossing = DOWN
        previous = bar.ticker, end, delta
        if crossing not in sides:
            continue
        side = sides[crossing]
        key = (bar.ticker, end.date(), side)
        if key in emitted:
            continue
        emitted.add(key)
        ident = f"{bar.ticker}:{end.date()}:{side}"
        orders.append(Order(ident, bar.ticker, end, side, quantity))
        hits.append({"order_id": ident, "symbol": bar.ticker, "signal": crossing, "side": side,
                     "known_at": end.isoformat(), "price": row["price"], "vwap": row["vwap"],
                     "source": bar.source})
    return hits, orders
