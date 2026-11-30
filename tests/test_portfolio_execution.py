import unittest
from dataclasses import replace
from datetime import date,timedelta
from alphastock.domain import Bar,Series
from alphastock.portfolio_execution import rebalance

def sample(ticker,basis,locked=False):
    bars=tuple(Bar(date(2024,1,2)+timedelta(days=i),10,10,10,10,100000,False,10 if locked else 11,9,opening_volume=1000) for i in range(4))
    return Series(ticker,basis,bars[-1].day,"fixture",bars)

class TestPortfolioExecution(unittest.TestCase):
    def test_cash_and_next_open(self):
        names=["600519.SH","000001.SZ"]
        raw={t:sample(t,"raw") for t in names};adj={t:sample(t,"hfq") for t in names}
        d=raw[names[0]].bars
        r=rebalance(raw,adj,{d[0].day:{names[0]:.5,names[1]:.5},d[1].day:{names[1]:1}},capital=10000,slippage=0)
        self.assertTrue(all(x["cash"]>=0 for x in r["equity"]))
        self.assertEqual(r["orders"][0]["day"],str(d[1].day))
        self.assertEqual(r["positions"][names[0]],0)
        self.assertTrue(any(x["side"]=="sell" for x in r["orders"]))
    def test_limit_and_capacity(self):
        t="600519.SH";raw={t:sample(t,"raw",True)};adj={t:sample(t,"hfq")}
        r=rebalance(raw,adj,{raw[t].bars[0].day:{t:1}},participation=.1)
        self.assertEqual(r["positions"][t],0)
        self.assertEqual(r["orders"][0]["reason"],"LIMIT_UP")
        raw={t:sample(t,"raw")}
        r=rebalance(raw,adj,{raw[t].bars[0].day:{t:1}},participation=.1,slippage=0)
        self.assertEqual(r["positions"][t],100)
