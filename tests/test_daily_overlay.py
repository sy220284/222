import importlib.util,unittest
from datetime import date,timedelta
from alphastock.domain import Series,Bar
from alphastock.service import Workbench

@unittest.skipUnless(importlib.util.find_spec("polars"),"intraday optional dependency")
class TestDailyOverlay(unittest.TestCase):
    def test_shift_group_and_next_open(self):
        from alphastock.daily_signals import evaluate
        start=date(2024,1,1)
        def series(ticker,basis,prices):
            return Series(ticker,basis,start+timedelta(days=len(prices)-1),"fixture",
                tuple(Bar(start+timedelta(days=i),p,p,p,p,1000,False,2*p,p/2) for i,p in enumerate(prices)))
        s=series("600519.SH","hfq",[10,11,12,13,14])
        t=series("000001.SZ","hfq",[20,19,18,17,16])
        conditions=[{"left":"close","op":">","right":"field:close","rightDays":1}]
        result=evaluate([s,t],conditions)
        by={x:[r["matched"] for r in result["rows"] if r["symbol"]==x] for x in (s.ticker,t.ticker)}
        self.assertEqual(by[s.ticker],[False,True,True,True,True])
        self.assertEqual(by[t.ticker],[False]*5)
        raw=series(s.ticker,"raw",[10,11,12,13,14])
        w=Workbench({s.ticker:s},{s.ticker:raw})
        result=w.backtest(s.ticker,configuration={"conditions":conditions})
        self.assertEqual(result["orders"][0]["date"],"2024-01-03")
        self.assertEqual(result["signal_definition"]["conditions"],conditions)
        with self.assertRaises(ValueError):evaluate([s],[{"left":"close","op":">","right":1,"leftDays":-1}])
        with self.assertRaises(ValueError):evaluate([s],[{"left":"close","op":">","right":"field:unknown"}])
