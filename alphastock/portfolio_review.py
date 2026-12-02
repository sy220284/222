"""Reconstruct holdings and P&L from the frozen inputs of a simulated account."""
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal

from . import evidence, journal, research_job
from .minute import clock
from .rules import money

SUPPORTED = {"portfolio-backtest", "minute-replay", "minute-strategy"}


def from_run(path, ident=None, task_id=None):
    if (ident is None) == (task_id is None):
        raise ValueError("提供一个回测归档编号或研究任务编号")
    with closing(evidence.connect(path)) as db:
        if task_id is None:
            receipt = journal.detail(db, ident)
            action, state, request, result = (receipt[k] for k in ("action","status","request","result"))
        else:
            task = research_job.status(path, task_id, include_result=True)
            action, state, result = task["action"], task["state"], task.get("result")
            request = evidence.load(db, task["input_digest"])["value"]
        if state != "completed" or action not in SUPPORTED or not isinstance(result, dict):
            raise ValueError("持仓复盘需要已完成的组合或分钟回测档案")
        end = result["equity"][-1]
        initial = money(request["arguments"].get("parameters", {}).get("capital", 100000))
        marks = _marks(db, action, request, end)
    return {"run_id_reviewed": ident, "task_id_reviewed": task_id, "as_of": end.get("day", end.get("time")),
            **review(result, initial, marks)}


def _marks(db, action, request, end):
    marks = {}
    if action == "portfolio-backtest":
        cutoff = date.fromisoformat(end["day"])
        for item in request["input_series"]:
            if item["basis"] != "raw" or item["symbol"] not in end["positions"]:
                continue
            series = evidence.load(db, item["digest"])["value"]
            matches = [b for b in series["bars"] if date.fromisoformat(b["day"]) == cutoff]
            if len(matches) == 1:
                marks[item["symbol"]] = (money(matches[0]["close"]), end["day"])
    else:
        cutoff = clock(datetime.fromisoformat(end["time"]))
        latest = {}
        for bar in request["arguments"]["bars"]:
            stamp = clock(datetime.fromisoformat(bar["end"]))
            symbol = bar["ticker"].upper()
            if stamp <= cutoff and (symbol not in latest or stamp > latest[symbol]):
                latest[symbol] = stamp
                marks[symbol] = (money(bar["close"]), stamp.isoformat())
    return marks


def review(result, initial, marks):
    fills = result.get("fills")
    if fills is None:
        fills = [item for item in result["orders"] if item["status"] == "filled"]
    ending = result["equity"][-1]
    positions = ending["positions"]
    unsettled = ending.get("shares_receivable", {})
    rows = {}
    for symbol in sorted(set(positions) | set(unsettled) | {f["symbol"] for f in fills}):
        rows[symbol] = dict.fromkeys(("buys", "sells", "fees", "dividend_tax", "dividend_entitled", "dividend_paid"), Decimal(0))
    for fill in fills:
        row = rows[fill["symbol"]]
        side = "buys" if fill["side"] == "buy" else "sells"
        row[side] += money(fill["price"]) * fill["quantity"]
        row["fees"] += money(fill["fee"])
        row["dividend_tax"] += money(fill.get("dividend_tax", 0))
    for event in result.get("corporate_actions", []):
        if event["symbol"] not in rows:
            continue
        row = rows[event["symbol"]]
        if event["type"] == "entitlement":
            row["dividend_entitled"] += money(event["cash_receivable"])
        elif event["type"] == "cash_payment":
            row["dividend_paid"] += money(event["cash_credit"])

    contributions = []
    for symbol, row in rows.items():
        held, receivable = positions.get(symbol, 0), unsettled.get(symbol, 0)
        if (held or receivable) and symbol not in marks:
            raise ValueError(f"复盘缺少归档原始行情估值：{symbol}")
        price, mark_at = marks.get(symbol, (Decimal(0), None))
        marked = (held + receivable) * price
        pnl = row["sells"] - row["buys"] - row["fees"] - row["dividend_tax"] + row["dividend_entitled"] + marked
        contributions.append({"symbol": symbol, "shares": held, "shares_receivable": receivable,
                              "mark": float(price) if mark_at else None, "mark_at": mark_at,
                              "market_value_with_receivables": float(marked), "net_pnl": float(pnl),
                              **{k: float(v) for k, v in row.items()}})
    total = money(ending["equity"]) - initial
    if sum((money(r["net_pnl"]) for r in contributions), Decimal(0)) != total:
        raise ValueError("持仓盈亏归因与账本总资产无法对账")
    return {"initial_equity": float(initial), "ending_equity": ending["equity"], "net_pnl": float(total),
            "cash": ending["cash"], "cash_receivable": ending.get("cash_receivable", 0),
            "contributions": contributions, "equity": result["equity"], "simulated": True}
