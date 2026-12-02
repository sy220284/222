import unittest
from dataclasses import replace
from alphastock.minute import replay,Order
from test_minute_factor import at,bar

class TestP6MinuteCausality(unittest.TestCase):
    def test_partial_remainder_not_a_new_order(self):
        d="2024-01-02";t="688981.SH"
        bars=[replace(bar(d,"09:30","09:31",200),ticker=t),replace(bar(d,"09:31","09:32",1),ticker=t)]
        r=replay(bars,[Order("b",t,at(d,"09:30"),"buy",201)],participation=1,slippage=0)
        self.assertEqual([f["quantity"] for f in r["fills"]],[200,1])
        self.assertEqual(r["orders"][0]["status"],"filled")
        self.assertAlmostEqual(sum(f["commission"] for f in r["fills"]),5)
    def test_same_bucket_sale_cannot_finance_buy(self):
        d1="2024-01-02";d2="2024-01-03";a="000001.SZ";b="600519.SH"
        bars=[replace(bar(d1,"09:30","09:31"),ticker=a),
              replace(bar(d2,"09:30","09:31"),ticker=a),bar(d2,"09:30","09:31"),bar(d2,"09:31","09:32")]
        orders=[Order("entry",a,at(d1,"09:30"),"buy",100),
                Order("a-sale",a,at(d2,"09:30"),"sell",100),
                Order("b-buy",b,at(d2,"09:30"),"buy",100)]
        r=replay(bars,orders,capital=1015,participation=.1,slippage=0)
        # At most the small cash residual can be used in the sale bucket.
        same=[f for f in r["fills"] if f["id"]=="b-buy" and f["time"]==at(d2,"09:31").isoformat()]
        self.assertLess(sum(f["quantity"] for f in same),10)
        self.assertTrue(any(f["id"]=="b-buy" and f["time"]==at(d2,"09:32").isoformat() for f in r["fills"]))
        self.assertTrue(all(e["cash"]>=0 for e in r["equity"]))
        self.assertEqual(len(r["equity"]),3)
        self.assertEqual(r,replay(list(reversed(bars)),list(reversed(orders)),capital=1015,participation=.1,slippage=0))
    def test_cross_interval_rejected_and_zero_capacity_reason(self):
        d="2024-01-02";t="600519.SH"
        with self.assertRaises(ValueError):replay([bar(d,"09:30","09:32"),replace(bar(d,"09:31","09:33"),ticker="000001.SZ")],[])
        r=replay([bar(d,"09:30","09:31",0)],[Order("b",t,at(d,"09:30"),"buy",100)])
        self.assertEqual(r["orders"][0]["reason"],"NO_EXECUTION_CAPACITY")
    def test_t1_specific_reason(self):
        d="2024-01-02";t="600519.SH"
        r=replay([bar(d,"09:30","09:31"),bar(d,"09:31","09:32")],
                 [Order("b",t,at(d,"09:30"),"buy",100),Order("s",t,at(d,"09:31"),"sell",100)],participation=.1,slippage=0)
        self.assertEqual(r["orders"][1]["reason"],"T_PLUS_1")
