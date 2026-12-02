import unittest
from datetime import date,timedelta
from decimal import Decimal
from dataclasses import replace
from alphastock.dividend_tax import DividendTaxBook,rate
from alphastock.settlement import CorporateAction
from alphastock.backtest import run
from alphastock.portfolio_execution import rebalance
from alphastock.minute import replay,Order
from test_minute_factor import at,bar
import test_p5_settlement

class TestP6DividendTax(unittest.TestCase):
    def test_calendar_boundaries_fifo(self):
        t="000001.SZ";book=DividendTaxBook("cn_personal_cash_dividend")
        a=date(2023,1,10);b=date(2024,1,10);c=date(2024,2,1);d=date(2024,2,10)
        for x in (a,b,c):book.buy(t,x,100)
        ev=CorporateAction(date(2024,2,2),1,1,"fixture",record_day=c)
        book.entitlement(t,ev,300)
        self.assertEqual(rate(b,d),Decimal(".20"))
        self.assertEqual(rate(b,date(2024,2,11)),Decimal(".10"))
        self.assertEqual(book.quote(t,d,250),Decimal("30.00"))
        self.assertEqual(book.sell(t,d,250),Decimal("30.00"))
        self.assertEqual(book.quote(t,d,50),Decimal("10.00"))
        self.assertEqual(book.paid,Decimal("30.00"))
    def test_same_tax_across_engines(self):
        days,raw,adj=test_p5_settlement.TestSettlement().sample();t=raw.ticker
        ev=CorporateAction(days[2],1,1,"fixture",days[4],record_day=days[1])
        opts={"capital":1006,"slippage":0,"dividend_tax_mode":"cn_personal_cash_dividend"}
        single=run(raw,adj,{days[0]:1,days[1]:0},actions=[ev],**opts)
        group=rebalance({t:raw},{t:adj},{days[0]:{t:1},days[1]:{}},actions={t:[ev]},**opts)
        bars=[]
        for d,p in zip(days[1:],[10,9,9,9]):
            m=bar(str(d),"09:30","09:31")
            bars.append(replace(m,open=p,high=p,low=p,close=p,amount=p*m.volume,limit_up=p*1.1,limit_down=p*.9))
        minute=replay(bars,[Order("b",t,at(str(days[1]),"09:30"),"buy",100),Order("s",t,at(str(days[2]),"09:30"),"sell",100)],
                      participation=.1,actions={t:[ev]},**opts)
        self.assertEqual(single["dividend_tax_paid"],20)
        self.assertEqual(single["cash"],group["cash"]);self.assertEqual(single["cash"],minute["cash"])
        self.assertEqual(minute["dividend_tax_paid"],20)
        self.assertGreater(minute["equity"][1]["cash_receivable"],0)
        self.assertEqual(minute["cash_receivable"],0)
    def test_unsupported_tax_events_fail(self):
        book=DividendTaxBook("cn_personal_cash_dividend");t="600519.SH";d=date(2024,1,4)
        for ev in (CorporateAction(d,1,1,"fixture"),CorporateAction(d,0,2,"fixture",record_day=d-timedelta(days=1))):
            with self.assertRaises(ValueError):book.validate_event(t,ev)
