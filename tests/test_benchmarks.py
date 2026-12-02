import unittest,tempfile
from dataclasses import replace
from alphastock.workspace import Workspace
from alphastock.learning import features
from alphastock.backtest import run
from test_workbench import sample

class TestBenchmarks(unittest.TestCase):
    def test_index_separation(self):
        s=sample("600519.SH","hfq")
        i=replace(sample("000001.SH","raw"),asset_type="index")
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp);w.save([s,i])
            b=w.workbench()
            self.assertNotIn(i.ticker,b.adjusted)
            self.assertNotIn(i.ticker,b.raw)
            r=w.dispatch("analyze",{"ticker":s.ticker,"benchmark":i.ticker})
            self.assertEqual(r["relative_strength"]["benchmark_type"],"index")
            self.assertAlmostEqual(r["relative_strength"]["correlation"],1)
            self.assertAlmostEqual(w.dispatch("portfolio",{"weights":{s.ticker:1},"benchmark":i.ticker})["excess_return"],0)
        with self.assertRaises(ValueError):features(i)
        with self.assertRaises(ValueError):run(i,replace(s,ticker=i.ticker),{})
