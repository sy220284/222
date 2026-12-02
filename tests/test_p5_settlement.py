import unittest
from datetime import date,timedelta
from dataclasses import replace
from decimal import Decimal
from alphastock.domain import Bar,Series
from alphastock.settlement import CorporateAction
from alphastock.backtest import run
from alphastock.portfolio_execution import rebalance
from alphastock.rules import transfer_rate

class TestSettlement(unittest.TestCase):
    def sample(self):
        days=[date(2026,6,1)+timedelta(days=i) for i in range(5)]
        raw=Series("600519.SH","raw",days[-1],"fixture",tuple(Bar(d,p,p,p,p,100000,False,p*1.1,p*.9) for d,p in zip(days,[10,10,9,9,9])))
        adj=replace(raw,basis="hfq",bars=tuple(replace(b,open=10,high=10,low=10,close=10) for b in raw.bars))
        return days,raw,adj
    def test_delayed_cash_after_sale_both_engines(self):
        days,raw,adj=self.sample();t=raw.ticker
        event=CorporateAction(days[2],1,1,"fixture",days[4])
        r=rebalance({t:raw},{t:adj},{days[0]:{t:1},days[1]:{}},capital=10000,slippage=0,actions={t:[event]})
        s=run(raw,adj,{days[0]:1,days[1]:0},capital=10000,slippage=0,actions=[event])
        self.assertEqual(r["equity"][2]["positions"][t],0)
        self.assertGreater(r["equity"][2]["cash_receivable"],0)
        self.assertEqual(r["equity"][4]["cash_receivable"],0)
        self.assertEqual(r["corporate_actions"][-1]["day"],str(days[4]))
        self.assertAlmostEqual(r["net_return"],s["net_return"])
    def test_pending_shares_unavailable_until_listing(self):
        days,raw,adj=self.sample();t=raw.ticker
        raw=replace(raw,bars=tuple(Bar(d,p,p,p,p,100000,False,p*1.1,p*.9) for d,p in zip(days,[10,10,5,5,5])))
        event=CorporateAction(days[2],0,2,"fixture",listing_day=days[4])
        r=rebalance({t:raw},{t:adj},{days[0]:{t:1},days[1]:{},days[3]:{}},capital=10000,slippage=0,actions={t:[event]})
        self.assertGreater(r["equity"][2]["shares_receivable"][t],0)
        self.assertEqual(r["positions"][t],0)
        self.assertEqual(r["shares_receivable"],{})
    def test_fee_and_dates(self):
        self.assertEqual(transfer_rate("600519.SH",date(2022,4,29)),Decimal("0.00001"))
        self.assertEqual(transfer_rate("600519.SH",date(2022,4,28)),Decimal("0.00002"))
        with self.assertRaises(ValueError):CorporateAction(date(2024,1,2),1,1,"issuer",date(2024,1,1))

    def test_wrong_terms_rejected_by_all_daily_entry_points(self):
        from alphastock.p5_cost import check_action_coverage
        days,raw,adj=self.sample();t=raw.ticker
        for event in (CorporateAction(days[2],.5,1,"fixture"),
                      CorporateAction(days[2],0,1.2,"fixture"),
                      CorporateAction(days[3],1,1,"fixture")):
            with self.subTest(event=event):
                with self.assertRaisesRegex(ValueError,"复权因子不一致"):
                    run(raw,adj,{days[0]:0},actions=[event])
                with self.assertRaisesRegex(ValueError,"复权因子不一致"):
                    rebalance({t:raw},{t:adj},{days[0]:{}},actions={t:[event]})
                with self.assertRaisesRegex(ValueError,"复权因子不一致"):
                    check_action_coverage(raw,adj,[event])

    def test_decimal_entitlement_half_cent(self):
        from alphastock.settlement import SettlementBook
        b=SettlementBook();d=date(2024,1,2)
        b.entitlement("600519.SH",CorporateAction(d,.145,1,"fixture"),7)
        self.assertEqual(b.receivable_cash(),Decimal("1.02"))
