import importlib.util
import json
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.request import Request, urlopen

from alphastock.mcp import dispatch
from alphastock.minute_strategy import DOWN, UP, run
from alphastock.upstream_research import ipo_schedule
from alphastock.web import make_handler
from alphastock.workspace import Workspace
from test_workbench import sample

TICKER = "600519.SH"


def mcp_call(w, name, args):
    reply = dispatch(w, {"id": 1, "method": "tools/call",
                         "params": {"name": name, "arguments": args}})["result"]
    text = reply["content"][0]["text"]
    if reply["isError"]:
        raise ValueError(text)
    return json.loads(text)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        series = sample(TICKER, "hfq")
        self.as_of = series.as_of.isoformat()
        self.w = Workspace(self.temp.name, initial={TICKER: series})

    def test_mcp_option_types(self):
        args = {"ticker": TICKER, "as_of": self.as_of, "start": "2024-01-01"}
        with patch("alphastock.upstream_research.corporate", return_value={}) as prod:
            mcp_call(self.w, "corporate-events", {**args, "kind": "institution-survey", "detail": True})
            self.assertIs(prod.call_args.args[-1], True)
            with self.assertRaisesRegex(ValueError, "参数类型错误"):
                mcp_call(self.w, "corporate-events", {**args, "kind": "institution-survey", "detail": 1})
        with patch("alphastock.chip_model.baostock_chip", return_value={}) as chip:
            mcp_call(self.w, "chip-model", {**args, "include_history": True})
            self.assertIs(chip.call_args.args[-1], True)

    def test_archive_reuse_through_desktop_api_and_agent(self):
        evidence = {"as_of": self.as_of, "status": "available", "pit_is_exact": False,
                    "quality": "historical_reconstructed", "source": "example", "rows": [{"value": 3}]}
        args = {"as_of": self.as_of, "start": "2024-01-01"}
        with patch("alphastock.upstream_research.macro", return_value=evidence):
            macro = mcp_call(self.w, "macro-data", {**args, "kind": "lpr"})
        with patch("alphastock.upstream_research.corporate", return_value={**evidence, "symbol": TICKER}):
            corporate = mcp_call(self.w, "corporate-events", {**args, "ticker": TICKER, "kind": "lockup"})
        query = {"ticker": TICKER, "as_of": self.as_of, "basis": "hfq",
                 "evidence_run_ids": [macro["run_id"], corporate["run_id"]]}
        agent = mcp_call(self.w, "research", query)
        with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.w)) as server:
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with urlopen(base + "/api/session", timeout=3) as response:
                    token = json.load(response)["token"]
                req = Request(base + "/api/action", json.dumps({"action": "research", "args": query}).encode(),
                              headers={"Content-Type": "application/json", "X-AlphaStock-Token": token})
                with urlopen(req, timeout=3) as response:
                    desktop = json.load(response)
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(agent["evidence_digest"], desktop["evidence_digest"])
        for ident in query["evidence_run_ids"]:
            record = desktop["evidence"][f"data_{ident}"]
            self.assertFalse(record["decision_time_eligible"])
            self.assertEqual(record["record"]["quality"], "historical_reconstructed")
        with patch("alphastock.upstream_research.corporate", return_value={**evidence, "symbol": "000001.SZ"}):
            other = mcp_call(self.w, "corporate-events", {**args, "ticker": "000001.SZ", "kind": "lockup"})
        with self.assertRaisesRegex(ValueError, "证券"):
            mcp_call(self.w, "research", {**query, "evidence_run_ids": [other["run_id"]]})
        with self.assertRaisesRegex(ValueError, "白名单"):
            mcp_call(self.w, "research", {**query, "interpret": True})

    @unittest.skipUnless(all(importlib.util.find_spec(x) for x in ("pandas", "requests")), "data extra unavailable")
    def test_ipo_retains_future_dates_and_unpriced_nulls(self):
        from alphastock.vendor import a_stock_events as v

        raw = {"SECURITY_CODE": "920001", "SECURITY_NAME": "样本", "APPLY_DATE": "2024-07-02", "ISSUE_PRICE": 0}
        with patch.object(v, "_em_event_rows", return_value=[raw]), patch(
            "alphastock.upstream_research._now", return_value=datetime(2024, 7, 1, tzinfo=timezone.utc)
        ):
            result = mcp_call(self.w, "ipo-calendar", {"limit": 3})
        self.assertEqual(result["quality"], "current_schedule")
        self.assertEqual(result["as_of"], "2024-07-01")
        self.assertEqual(result["rows"][0]["apply_date"], "2024-07-02")
        self.assertIsNone(result["rows"][0]["issue_price"])
        with self.assertRaises(ValueError):
            ipo_schedule(True)

    @unittest.skipUnless(importlib.util.find_spec("polars"), "intraday extra unavailable")
    def test_signal_order_and_fill_use_different_intervals(self):
        first = datetime.fromisoformat("2024-03-28T09:30:00+08:00")
        bars = []
        for day, prices in ((0, (10, 11, 10, 9)), (1, (11, 10, 9))):
            for i, price in enumerate(prices):
                start = first + timedelta(days=day, minutes=i)
                end = start + timedelta(minutes=1)
                bars.append({"ticker": TICKER, "start": start.isoformat(), "end": end.isoformat(),
                             "open": price, "high": price, "low": price, "close": price, "volume": 10000,
                             "amount": 10000 * price, "suspended": False, "limit_up": 12, "limit_down": 8,
                             "source": "fixture"})
        payload = {"bars": bars, "strategy": {"quantity": 100, "buy_signal": UP, "sell_signal": DOWN},
                   "parameters": {"participation": .1, "slippage": 0}}
        agent = mcp_call(self.w, "minute-strategy", payload)
        self.assertEqual(agent["evidence_digest"], self.w.dispatch("minute-strategy", payload)["evidence_digest"])
        path = Path(self.temp.name) / "minute.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        cli = subprocess.check_output([sys.executable, "-m", "alphastock.cli", "workspace-action",
                                       "--workspace", self.temp.name, "--tool", "minute-strategy",
                                       "--arguments-file", str(path)])
        self.assertEqual(agent["evidence_digest"], json.loads(cli)["evidence_digest"])
        self.assertEqual([s["vwap"] for s in agent["signals"][:2]], [10.5, 31/3])
        self.assertEqual([f["side"] for f in agent["fills"]], ["buy", "sell"])
        self.assertIn("T_PLUS_1", [o["reason"] for o in agent["orders"]])
        for fill in agent["fills"]:
            signal = next(s for s in agent["signals"] if s["order_id"] == fill["id"])
            self.assertLess(signal["known_at"], fill["time"])
        self.assertEqual(run({**payload, "bars": bars[:2]})["signals"], agent["signals"][:1])
        self.assertEqual(run({**payload, "bars": bars[:2]})["fills"], [])
        with self.assertRaisesRegex(ValueError, "缺少开盘或连续分钟"):
            run({**payload, "bars": bars[1:]})

    @unittest.skipUnless(importlib.util.find_spec("polars"), "intraday extra unavailable")
    def test_conditions_rank_at_signal_time_and_share_cash(self):
        low, high = "000001.SZ", "600519.SH"
        start = datetime.fromisoformat("2024-03-28T09:30:00+08:00")
        bars = []
        for ticker, prices in ((low, (10, 11, 11)), (high, (10, 12, 12))):
            for i, price in enumerate(prices):
                bars.append({"ticker": ticker, "start": (start + timedelta(minutes=i)).isoformat(),
                             "end": (start + timedelta(minutes=i+1)).isoformat(), "open": price, "high": price,
                             "low": price, "close": price, "volume": 10000, "amount": 10000 * price,
                             "suspended": False, "limit_up": 15, "limit_down": 5, "source": "fixture"})
        strategy = {"quantity": 100, "buy_conditions": [
            {"left": "price", "op": "cross_up", "right": "field:vwap"},
            {"left": "pct_from_open", "op": ">", "right": 0.05}],
            "buy_rank": {"field": "pct_from_open", "direction": "desc", "limit": 1}}
        params = {"capital": 1210, "participation": .1, "slippage": 0}
        payload = {"bars": bars, "strategy": strategy, "parameters": params}
        result = mcp_call(self.w, "minute-strategy", payload)
        self.assertEqual(result["evidence_digest"], self.w.dispatch("minute-strategy", payload)["evidence_digest"])
        self.assertEqual({r["symbol"]: r["status"] for r in result["screening"]},
                         {low: "rank_limit", high: "selected"})
        self.assertEqual([r["symbol"] for r in result["fills"]], [high])
        self.assertEqual(result["fills"][0]["fee"], 5.01)
        self.assertEqual(result["signals"][0]["known_at"], "2024-03-28T09:32:00+08:00")
        self.assertEqual(result["fills"][0]["time"], "2024-03-28T09:33:00+08:00")
        prefix = [b for b in bars if b["end"] <= result["signals"][0]["known_at"]]
        self.assertEqual(run({**payload, "bars": prefix})["screening"], result["screening"])
        self.assertEqual(run({**payload, "bars": prefix})["fills"], [])

        second = {**strategy, "buy_rank": {**strategy["buy_rank"], "limit": 2}}
        exhausted = run({**payload, "strategy": second})
        self.assertEqual([r["symbol"] for r in exhausted["signals"]], [high, low])
        self.assertEqual([r["symbol"] for r in exhausted["fills"]], [high])
        self.assertIn("INSUFFICIENT_CASH_OR_SELLABLE", [r["reason"] for r in exhausted["orders"]])
        with self.assertRaisesRegex(ValueError, "右值"):
            run({**payload, "strategy": {**strategy, "buy_conditions": [
                {"left": "price", "op": ">", "right": "field:future"}]}})
