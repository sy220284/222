import importlib.util,unittest
from datetime import date,timedelta
from dataclasses import replace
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

    def test_unknown_or_suspended_status_cannot_create_exit_target(self):
        from alphastock.daily_signals import evaluate,targets
        start=date(2024,1,2)
        prices=[10,11,11,9,8]
        condition=[{"left":"close","op":">","right":9}]
        for state in (None,True):
            with self.subTest(state=state):
                bars=tuple(Bar(start+timedelta(days=i),p,p,p,p,0 if i==2 and state is True else 1000,
                    state if i==2 else False,2*p,p/2) for i,p in enumerate(prices))
                adj=Series("600519.SH","hfq",bars[-1].day,"fixture",bars)
                raw=replace(adj,basis="raw")
                rows=evaluate([adj],condition)["rows"]
                self.assertTrue(rows[2]["condition_result"])
                self.assertIsNone(rows[2]["target"])
                self.assertFalse(rows[2]["matched"])
                self.assertNotIn(bars[2].day,targets(adj,condition))
                result=Workbench({adj.ticker:adj},{raw.ticker:raw}).backtest(
                    adj.ticker,configuration={"conditions":condition,"execution":{"slippage":0}})
                fills=[(o["date"],o["side"]) for o in result["orders"] if o["status"]=="filled"]
                self.assertEqual(fills,[(str(bars[1].day),"buy"),(str(bars[4].day),"sell")])

    def test_native_conditions_in_rolling_selection_and_holdout(self):
        from test_p6_walkforward import pair
        raw,adj=pair()
        conditions=[[{"left":"close","op":">","right":1}],[{"left":"close","op":"<","right":1}]]
        config={"parameters":[],"condition_sets":conditions,"holdout":10,"execution":{"capital":10000,"slippage":0}}
        def run(r,a):
            return Workbench({a.ticker:a},{r.ticker:r}).walkforward(a.ticker,train=20,test=10,configuration=config)
        result=run(raw,adj)
        final=result["final_holdout"]
        self.assertEqual(final["strategy_kind"],"conditions")
        self.assertEqual(final["parameters"],conditions[0])
        self.assertEqual(final["selection"][0]["parameters"],conditions[0])
        self.assertEqual(final["strategy"]["orders"][0]["date"],final["test_start"])
        changed=tuple(replace(b,open=b.open*1.02,high=b.high*1.02,low=b.low*1.02,close=b.close*1.02)
                      if i>=80 else b for i,b in enumerate(adj.bars))
        later=run(replace(raw,bars=changed),replace(adj,bars=changed))
        self.assertEqual(result["folds"],later["folds"])
        self.assertEqual(final["selection"],later["final_holdout"]["selection"])
        with self.assertRaises(ValueError):
            Workbench({adj.ticker:adj},{raw.ticker:raw}).walkforward(adj.ticker,train=20,test=10,
                configuration={**config,"condition_sets":[conditions[0],conditions[0]]})
