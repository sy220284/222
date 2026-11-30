import unittest
from datetime import date,timedelta
from alphastock.rules import derive_band,stamp_rate,buy_quantity,sell_quantity
from alphastock.domain import Bar,Series
from alphastock.backtest import run,CorporateAction
from alphastock.multiscale import aggregate,structure

def s(prices,basis="hfq",**kwargs):
    bars=tuple(Bar(date(2024,1,1)+timedelta(days=i),p,p,p,p,100000,False,p*1.2,p*.8,**kwargs) for i,p in enumerate(prices))
    return Series("600519.SH",basis,bars[-1].day,"fixture",bars)

class TestRules(unittest.TestCase):
    def test_dates(self):
        def band(t,d,st): return derive_band(t,date.fromisoformat(d),10,risk_warning=st,session_kind="ordinary").upper
        self.assertEqual(band("300001.SZ","2020-08-23",False),11)
        self.assertEqual(band("300001.SZ","2020-08-24",False),12)
        self.assertEqual(band("600519.SH","2026-07-03",True),10.5)
        self.assertEqual(band("600519.SH","2026-07-06",True),11)
        self.assertEqual(band("920001.BJ","2026-07-06",False),13)
        self.assertEqual(float(stamp_rate(date(2023,8,27))),.001)
        self.assertEqual(float(stamp_rate(date(2023,8,28))),.0005)
        self.assertEqual(buy_quantity("688001.SH",203),203)
        self.assertEqual(sell_quantity("600519.SH",75,75),75)
    def test_qfq_reject_prefix(self):
        a=s([10,11],"qfq")
        with self.assertRaises(ValueError): a.prefix(a.bars[0].day)
    def test_liquidity(self):
        raw=s([10,10,10,10],"raw",opening_volume=1000)
        adj=s([10,10,10,10])
        out=run(raw,adj,{raw.bars[0].day:1,raw.bars[2].day:0},max_open_participation=.1)
        self.assertEqual([o["shares"] for o in out["orders"]],[100,100,100])
        self.assertEqual(out["shares"],100)
    def test_action(self):
        raw=s([10,10,5,5],"raw")
        adj=s([10,10,10,10])
        with self.assertRaises(ValueError): run(raw,adj,{raw.bars[0].day:1})
        out=run(raw,adj,{raw.bars[0].day:1},actions=[CorporateAction(raw.bars[2].day,0,2,"fixture")])
        self.assertEqual(out["corporate_actions"][0]["shares_after"],out["corporate_actions"][0]["shares_before"]*2)
    def test_partial_wave(self):
        a=s([100,120,110,150,130,150])
        out=structure(a,.05)
        self.assertTrue(any(v["completed_pivots"]>=3 for v in out))
        self.assertEqual(aggregate(a,"week").bars[-1].close,150)
