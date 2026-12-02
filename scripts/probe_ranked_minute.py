"""Verify ranked minute strategy on frozen main-board and STAR-board data."""
import argparse
from collections import Counter
from dataclasses import asdict
from datetime import datetime, time, timedelta
import json
from pathlib import Path

import pyarrow.parquet as pq

from alphastock.domain import Bar, Series
from alphastock.mcp import dispatch
from alphastock.minute_snapshot import aggregate_snapshot
from alphastock.p1data import daily_package
from alphastock.rules import derive_band
from alphastock.workspace import Workspace
from probe_minute_snapshot import DAYS, FILE, FILE_SHA256, REPO, REVISION, download_verified

FILES = {
    "000001.SZ": (FILE, FILE_SHA256),
    "688981.SH": ("data/stock_1m/SH/688981.parquet",
                  "c38366a78f0a2800d6df958ff9dc1a494102d9ca2ec7281ab8e32c6279782253"),
}
STRATEGY = {
    "quantity": 200,
    "buy_conditions": [
        {"left": "price", "op": ">", "right": "field:vwap"},
        {"left": "pct_from_open", "op": ">", "right": 0},
    ],
    "sell_conditions": [{"left": "price", "op": "cross_down", "right": "field:vwap"}],
    "buy_rank": {"field": "pct_from_open", "direction": "desc", "limit": 1},
}


def load_verified_minutes(checkpoint, days):
    checkpoint.mkdir(parents=True, exist_ok=True)
    daily = {day: daily_package(day)["rows"] for day in days}
    bars, coverage = [], {}
    for ticker, (file, expected_hash) in FILES.items():
        path = checkpoint / f"{ticker}.parquet"
        download_verified(path, file, expected_hash)
        rows = pq.read_table(path, filters=[
            ("timestamp", ">=", datetime.combine(days[0], time.min)),
            ("timestamp", "<", datetime.combine(days[-1] + timedelta(days=1), time.min)),
        ]).to_pylist()
        day_bars = []
        for day in days:
            hits = [r for r in daily[day] if r["symbol"] == ticker and r["status"] == "priced"]
            if len(hits) != 1 or hits[0]["name"].startswith(("ST", "*ST")):
                raise ValueError(f"{ticker} {day} 缺少普通交易状态的日线校验样本")
            row = hits[0]
            rule = derive_band(ticker, day, row["previous_close"], risk_warning=False, session_kind="ordinary")
            day_bars.append(Bar(
                day, row["open"], row["high"], row["low"], row["close"], row["volume_shares"],
                False, rule.upper, rule.lower, amount=row["amount_cny"]))
        series = Series(ticker, "raw", days[-1], "通达信盘后包，规则推算普通限价", tuple(day_bars))
        minutes, audit = aggregate_snapshot(ticker, rows, series, days, f"{REPO}@{REVISION}", interval_minutes=1)
        if not audit["strict_pass"] or len(minutes) != 240*len(days):
            raise ValueError(f"{ticker} 跨板块分钟对账失败：{audit}")
        coverage[ticker] = {"minutes": len(minutes), "file_sha256": expected_hash, **audit}
        bars.extend({**asdict(b), "start": b.start.isoformat(), "end": b.end.isoformat()} for b in minutes)

    return bars,coverage


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", required=True, type=Path)
    args = parser.parse_args()
    bars,coverage=load_verified_minutes(args.checkpoint,DAYS)
    workspace = Workspace(args.checkpoint / "workspace")
    payload = {"bars": bars, "strategy": STRATEGY, "parameters": {"participation": .05, "slippage": 0}}
    desktop = workspace.dispatch("minute-strategy", payload)
    reply = dispatch(workspace, {"id": 1, "method": "tools/call",
                                 "params": {"name": "minute-strategy", "arguments": payload}})["result"]
    if reply["isError"]:
        raise RuntimeError(reply["content"][0]["text"])
    mcp = json.loads(reply["content"][0]["text"])
    if desktop["evidence_digest"] != mcp["evidence_digest"]:
        raise ValueError("工作区与 Agent 结果摘要不一致")
    known_at = {s["order_id"]: s["known_at"] for s in mcp["signals"]}
    if (len(mcp["fills"]) != 6 or len(mcp["orders"]) != 8
            or {f["symbol"] for f in mcp["fills"]} != set(FILES)
            or any(known_at[f["id"]] >= f["time"] or f["fee"] <= 0 for f in mcp["fills"])
            or {o["reason"] for o in mcp["orders"] if o["status"] == "rejected"}
                != {"INVALID_SELL_QUANTITY", "T_PLUS_1"}):
        raise ValueError("跨板块固定策略未通过成交、拒单、时点及费用校验")
    simultaneous = workspace.dispatch("minute-strategy", {
        **payload, "strategy": {
            "quantity": STRATEGY["quantity"], "buy_rank": STRATEGY["buy_rank"],
            "buy_conditions": [{"left": "vol_ratio_1m_today", "op": ">", "right": 0}],
        },
    })["screening"]
    first_hit = min(c["known_at"] for c in simultaneous)
    first_round = [c for c in simultaneous if c["known_at"] == first_hit]
    selected = [c for c in first_round if c["status"] == "selected"]
    rejected = [c for c in first_round if c["status"] == "rank_limit"]
    if (len(selected) != 1 or len(rejected) != 1
            or selected[0]["rank_value"] < rejected[0]["rank_value"]):
        raise ValueError("真实行情同分钟排名未选取最高分候选")
    # Preserve the original 960-minute baseline; add independent actual daily
    # history and a fixed, causal condition to the same minute dataset.
    from alphastock.historical_batch import HistoricalBatch
    from alphastock.evidence import series_payload
    from alphastock.daily_signals import evaluate
    from datetime import date
    begin=date(2024,3,1);last=DAYS[-1]
    manifest={"source":"BaoStock","start":str(begin),"end":str(last),"tickers":list(FILES),"version":"p6-minute-daily-gate-v1"}
    with HistoricalBatch(args.checkpoint/"daily-gate",manifest,log=lambda x:print(x,flush=True)) as batch:
        calendar=batch.calendar(begin,last)
        sessions=calendar["sessions"]
        prior=date.fromisoformat(sessions[sessions.index(str(last))-1])
        histories=[batch.series(t,"hfq",begin,prior) for t in FILES]
    history={"sessions":sessions,"series":[series_payload(s) for s in histories],"calendar_source":calendar["source"]}
    condition=[{"left":"close","op":">","right":"field:close","rightDays":1}]
    gate_payload={**payload,"strategy":{**STRATEGY,"buy_daily_conditions":condition},"daily_history":history}
    gated=workspace.dispatch("minute-strategy",gate_payload)
    gate_reply=dispatch(workspace,{"id":2,"method":"tools/call","params":{"name":"minute-strategy","arguments":gate_payload}})["result"]
    if gate_reply["isError"] or json.loads(gate_reply["content"][0]["text"])["evidence_digest"]!=gated["evidence_digest"]:
        raise ValueError("真实日线分钟组合的工作区与MCP摘要不一致")
    expected={(r["symbol"],r["day"]):r["target"] for r in evaluate(histories,condition)["rows"]}
    if len(gated["daily_filter"])!=len(FILES)*len(DAYS) or any(
        r["matched"] is None or r["matched"]!=expected[(r["symbol"],r["daily_as_of"])]
        or r["daily_as_of"]>=r["trade_date"] for r in gated["daily_filter"]):
        raise ValueError("真实日线筛选前一交易日口径不一致")
    allowed={(r["symbol"],r["trade_date"]) for r in gated["daily_filter"] if r["matched"]}
    if any((s["symbol"],s["known_at"][:10]) not in allowed for s in gated["signals"] if s["side"]=="buy"):
        raise ValueError("真实分钟入场绕过日线条件")
    result = {
        "daily_filter":gated["daily_filter"],"daily_filtered_signals":gated["signals"],
        "daily_filtered_orders":gated["orders"],"daily_filtered_digest":gated["evidence_digest"],
        "coverage": coverage, "screening": Counter(r["status"] for r in mcp["screening"]),
        "signals": mcp["signals"], "orders": mcp["orders"], "fills": mcp["fills"],
        "evidence_digest": mcp["evidence_digest"], "limit_source": "ordinary_rule_inferred",
        "simultaneous_ranking": first_round,
    }
    report = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
    (args.checkpoint / "report.json").write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
