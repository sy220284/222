from dataclasses import replace
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from alphastock.data import CNEquity
from alphastock import research_job
from alphastock.web import LocalHTTPServer, make_handler
from alphastock.workspace import Workspace
from test_portfolio_execution import sample


class DeliveryWorkflows(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        ticker = "600519.SH"
        self.raw = sample(ticker, "raw")
        self.adj = sample(ticker, "hfq")
        self.workspace = Workspace(root.name, {ticker: self.adj}, {ticker: self.raw})
        self.args = {"targets": {str(self.raw.bars[0].day): {ticker: 0.8}}}

    def test_local_listener_never_resolves_host_name(self):
        with patch("socket.getfqdn", side_effect=AssertionError("unexpected DNS lookup")), LocalHTTPServer(
                ("127.0.0.1", 0), make_handler(self.workspace)) as server:
            self.assertEqual(server.server_name, "127.0.0.1")
            self.assertGreater(server.server_port, 0)

    def test_cnequity_refuses_conflicting_execution_evidence(self):
        lake = CNEquity("http://127.0.0.1:9000")
        raw, adjusted = self.raw, self.adj
        status = [{"trade_date": str(b.day), "is_trading": True} for b in raw.bars]
        limits = [{"trade_date": str(b.day), "up_limit": 11, "down_limit": 9} for b in raw.bars]
        with patch.object(lake, "bars", side_effect=lambda *a: raw if a[1] == "raw" else adjusted), patch.object(
                lake, "dataset", side_effect=lambda name, *a: {"rows": status if name == "trading_status" else limits}):
            pair, _ = lake.execution_pair(raw.ticker, raw.bars[0].day, raw.as_of)
            self.assertEqual(pair.bars[0].limit_up, 11)
            limits[0]["up_limit"] = 9.99
            with self.assertRaisesRegex(ValueError, "原始价格区间"):
                lake.execution_pair(raw.ticker, raw.bars[0].day, raw.as_of)
            limits[0]["up_limit"] = 11
            status[0]["is_trading"] = False
            with self.assertRaisesRegex(ValueError, "交易状态"):
                lake.execution_pair(raw.ticker, raw.bars[0].day, raw.as_of)
            status[0]["is_trading"] = True
            adjusted = replace(self.adj, bars=(replace(self.adj.bars[0], volume=90), *self.adj.bars[1:]))
            with self.assertRaisesRegex(ValueError, "日期、股数或数据版本"):
                lake.execution_pair(raw.ticker, raw.bars[0].day, raw.as_of)

    def test_queue_cancel_and_resume_frozen_inputs(self):
        w = self.workspace
        direct = w.dispatch("portfolio-backtest", self.args)
        with patch("alphastock.research_job._start", side_effect=lambda path, ident: {"id": ident}):
            pending = w.dispatch("task-submit", {"action": "portfolio-backtest", "arguments": self.args})["id"]
        cancelled = w.dispatch("task-cancel", {"id": pending})
        self.assertEqual(cancelled["state"], "cancelled")
        w.save([replace(self.raw, source="updated source", bars=tuple(
            replace(b, limit_up=10) for b in self.raw.bars))])
        resumed = w.dispatch("task-resume", {"id": pending})
        self.assertEqual(resumed["input_digest"], cancelled["input_digest"])
        deadline = monotonic() + 12
        while resumed["state"] in ("queued", "running") and monotonic() < deadline:
            sleep(.1)
            resumed = Workspace(w.root).dispatch("task-status", {"id": resumed["id"], "include_result": True})
        self.assertEqual(resumed["state"], "completed", resumed)
        self.assertEqual(resumed["parent_id"], pending)
        self.assertEqual(resumed["result"]["orders"], direct["orders"])
        self.assertEqual(resumed["result"]["cash"], direct["cash"])
        reviewed = w.dispatch("portfolio-review", {"task_id": resumed["id"]})
        self.assertEqual(reviewed["ending_equity"], direct["equity"][-1]["equity"])
        with self.assertRaisesRegex(ValueError, "只开放本地"):
            w.dispatch("task-submit", {"action": "deepseek-research", "arguments": {}})

    def test_portfolio_review_reconciles_frozen_equity(self):
        w = self.workspace
        actual = w.dispatch("portfolio-backtest", self.args)
        last_close = self.raw.bars[-1].close
        w.save([replace(self.raw, bars=tuple(replace(b, close=12, high=12) for b in self.raw.bars))])
        review = w.dispatch("portfolio-review", {"id": actual["run_id"]})
        self.assertEqual(review["ending_equity"], actual["equity"][-1]["equity"])
        self.assertEqual(review["contributions"][0]["mark"], last_close)
        self.assertAlmostEqual(review["net_pnl"], review["contributions"][0]["net_pnl"])
        self.assertGreater(review["contributions"][0]["fees"], 0)

    def test_cancel_running_worker(self):
        w = self.workspace
        with patch("alphastock.research_job._start", side_effect=lambda path, ident: {"id": ident}):
            ident = w.dispatch("task-submit", {"action":"portfolio-backtest","arguments":self.args})["id"]
        spawn = subprocess.Popen
        started = Event()
        children = []

        def launch(args, **kwargs):
            child = spawn([sys.executable, "-c", "import time; time.sleep(20)"], **kwargs)
            children.append(child)
            started.set()
            return child

        supervisor = Thread(target=research_job.supervise, args=(w.path, ident))
        with patch("alphastock.research_job.subprocess.Popen", side_effect=launch):
            supervisor.start()
            try:
                self.assertTrue(started.wait(5))
                self.assertIn(w.dispatch("task-cancel", {"id":ident})["state"], ("cancelling", "cancelled"))
            finally:
                supervisor.join(6)
        self.assertFalse(supervisor.is_alive())
        self.assertIsNotNone(children[0].poll())
        state = w.dispatch("task-status", {"id":ident,"include_result":True})
        self.assertEqual(state["state"], "cancelled")
        self.assertIsNone(state["result_digest"])
