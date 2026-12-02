import unittest
from decimal import Decimal
from datetime import date
from alphastock.execution_fees import fill_fees,affordable_buy
from alphastock.backtest import run
from alphastock.portfolio_execution import rebalance
from alphastock.minute import Order,replay
from test_minute_factor import at,bar
from test_portfolio_execution import sample

class TestP6Execution(unittest.TestCase):
    def test_partial_order_fees_equal_whole_order(self):
        d=date(2024,1,2);p=Decimal("10.01");t="600519.SH"
        for side in ("buy","sell"):
            a=fill_fees(t,d,side,100,p)
            b=fill_fees(t,d,side,300,p,prior_gross=100*p)
            all_=fill_fees(t,d,side,400,p)
            for k in ("commission","stamp","transfer","total"):
                self.assertEqual(getattr(a,k)+getattr(b,k),getattr(all_,k))
    def test_binary_quantity_grid_matches_brute_force(self):
        p=Decimal("10");d=date(2024,1,2)
        from alphastock.rules import buy_quantity
        for t in ("600519.SH","688001.SH","920001.BJ"):
            fee=lambda q:fill_fees(t,d,"buy",q,p)
            for cash in (Decimal("1000"),Decimal("2006"),Decimal("3019"),Decimal("4999")):
                expected=max([0]+[q for q in range(1,501) if buy_quantity(t,q)==q and q*p+fee(q).total<=cash])
                self.assertEqual(affordable_buy(t,500,cash,p,fee),expected)
    def test_daily_portfolio_minute_fee_consistency(self):
        t="600519.SH";r=sample(t,"raw");a=sample(t,"hfq")
        d=r.bars[0].day;next_day=r.bars[1].day
        # Same 100 shares bought and sold; daily single holds one session.
        single=run(r,a,{d:1,next_day:0},capital=1006,slippage=0)
        group=rebalance({t:r},{t:a},{d:{t:1},next_day:{}},capital=1006,slippage=0)
        d1=str(next_day);d2=str(r.bars[2].day)
        minute=replay([bar(d1,"09:30","09:31"),bar(d2,"09:30","09:31")],
                      [Order("b",t,at(d1,"09:30"),"buy",100),Order("s",t,at(d2,"09:30"),"sell",100)],
                      capital=1006,participation=.1,slippage=0)
        self.assertEqual(single["cash"],group["cash"])
        self.assertEqual(single["cash"],minute["cash"])
        for s,g,m in zip(single["orders"],group["orders"],minute["fills"],strict=True):
            for key in ("commission","stamp","transfer","fee"):
                self.assertEqual(s[key],g[key]);self.assertEqual(s[key],m[key])
