import unittest,sqlite3
from datetime import date,timedelta
from alphastock.domain import Bar,Series
from alphastock.analysis import indicators,swings,relative,rsi
from alphastock.backtest import run
from alphastock.evaluation import connect,record,evaluate

def series(prices,basis="hfq",ticker="600519.SH",blocked=None):
    bars=tuple(Bar(date(2024,1,1)+timedelta(days=i),p,p,p,p,100000,False, p if i==blocked else p*1.1,p*.9) for i,p in enumerate(prices))
    return Series(ticker,basis,bars[-1].day,"fixture",bars)

class TestCore(unittest.TestCase):
    def test_indicators(self):
        s=series(list(range(10,80)))
        x=indicators(s)
        self.assertEqual(x["ma5"],77)
        self.assertEqual(x["rsi14"],100)
        self.assertEqual(rsi([10]*20)[-1],50)
        self.assertIsNone(indicators(series([10]))["ma5"])
    def test_causal_swing(self):
        s=series([100,110,120,112,100,110])
        prefix=s.prefix(s.bars[3].day)
        self.assertEqual(swings(prefix),[x for x in swings(s) if x["confirmed_at"]<=prefix.as_of.isoformat()])
        self.assertEqual(swings(s)[1]["confirmed_at"],s.bars[3].day.isoformat())
    def test_relative(self):
        s=series(list(range(10,80)))
        self.assertAlmostEqual(relative(s,s)["correlation"],1)
        self.assertAlmostEqual(relative(s,s)["beta"],1)
    def test_next_open_and_limit(self):
        raw=series([10,11,10,10],"raw",blocked=1)
        sig=series([10,11,10,10])
        result=run(raw,sig,{raw.bars[0].day:1,raw.bars[2].day:0})
        self.assertEqual([o["status"] for o in result["orders"]],["rejected","filled","filled"])
        self.assertEqual(result["orders"][1]["date"],raw.bars[2].day.isoformat())
        self.assertEqual(result["shares"],0)
        self.assertLess(result["net_return"],0)
    def test_unknown_rule(self):
        s=series([10,11])
        bars=tuple(Bar(b.day,b.open,b.high,b.low,b.close,b.volume) for b in s.bars)
        raw=Series(s.ticker,"raw",s.as_of,"fixture",bars)
        result=run(raw,s,{bars[0].day:1})
        self.assertEqual(result["orders"][0]["reason"],"MISSING_OR_SUSPENDED_EXECUTION_EVIDENCE")
    def test_ledger(self):
        db=connect(":memory:");s=series([10,11,12])
        i=record(db,s.ticker,s.bars[0].day.isoformat(),2,10,11,13,"up","hfq","test",{"input":"fixture"})
        self.assertTrue(evaluate(db,i,s)["interval_covered"])
        with self.assertRaises(sqlite3.IntegrityError): db.execute("UPDATE prediction SET lower=1")
        db.close()
    def test_future_data_rejected(self):
        s=series([10,11])
        with self.assertRaises(ValueError): Series(s.ticker,"raw",s.bars[0].day,"fixture",s.bars)

if __name__=="__main__": unittest.main()
