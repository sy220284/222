import unittest
from datetime import datetime,date,timedelta
from alphastock.minute import Minute,Order,replay
from alphastock.factors import compute,experiment
from test_providers_learning import sample

def at(d,t):return datetime.fromisoformat(d+"T"+t+":00+08:00")
def bar(d,t,end,volume=1000):
    return Minute("600519.SH",at(d,t),at(d,end),10,10.2,9.8,10,volume,volume*10,False,11,9,source="fixture")
class TestMinute(unittest.TestCase):
    def test_partial_cancel_and_t1(self):
        d="2024-01-02";next_day="2024-01-03"
        bars=[bar(d,"09:30","09:31"),bar(d,"09:31","09:32"),bar(d,"09:32","09:33"),
              bar(next_day,"09:30","09:31"),bar(next_day,"09:31","09:32")]
        orders=[Order("buy","600519.SH",at(d,"09:30"),"buy",300,cancel_at=at(d,"09:32")),
                Order("locked","600519.SH",at(d,"09:32"),"sell",100),
                Order("sell","600519.SH",at(next_day,"09:30"),"sell",200)]
        r=replay(bars,orders,participation=.1,slippage=0)
        self.assertEqual([x["quantity"] for x in r["fills"]],[100,100,100,100])
        self.assertEqual([o["status"] for o in r["orders"]],["cancelled","rejected","filled"])
        self.assertEqual(r["positions"]["600519.SH"],0)
        self.assertAlmostEqual(sum(x["commission"] for x in r["fills"]),10)
    def test_order_cannot_fill_past(self):
        d="2024-01-02";b=bar(d,"09:30","09:31")
        r=replay([b],[Order("later",b.ticker,at(d,"09:31"),"buy",100)],slippage=0)
        self.assertFalse(r["fills"])
class TestFactors(unittest.TestCase):
    def test_causal_and_safety(self):
        s=sample("600519.SH");e="rate(close, 20) / (std(close, 10) + 0.01)"
        out=compute(s,e);prefix=s.prefix(s.bars[100].day)
        self.assertEqual(out[:101],compute(prefix,e))
        for e in ("lag(close, -1)","__import__('os')","close.__class__","lag(close, 0)"):
            with self.assertRaises(ValueError):compute(s,e)
    def test_research(self):
        s=sample("600519.SH")
        r=experiment([s],["rate(close, 5)","rate(close, 20)"],5,s.bars[119].day,s.as_of)
        self.assertEqual(len(r["results"]),2)
        self.assertTrue(r["selection"])
