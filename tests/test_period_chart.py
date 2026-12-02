import unittest
from alphastock.service import Workbench
from alphastock.multiscale import aggregate
from alphastock.analysis import sma
from test_workbench import sample

class PeriodChartTests(unittest.TestCase):
    def test_same_backend_aggregation_and_indicator(self):
        s=sample("600519.SH","hfq")
        r=Workbench({s.ticker:s}).analyze(s.ticker)
        for period,rows in [("day",r["chart"]),*r["period_charts"].items()]:
            series=s if period=="day" else aggregate(s,period)
            self.assertEqual([row["day"] for row in rows],[str(b.day) for b in series.bars])
            self.assertEqual([row["close"] for row in rows],[b.close for b in series.bars])
            self.assertEqual([row["volume"] for row in rows],[b.volume for b in series.bars])
            self.assertEqual([row["ma20"] for row in rows],sma([b.close for b in series.bars],20))
