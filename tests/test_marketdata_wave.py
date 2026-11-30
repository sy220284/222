import unittest
from datetime import date
from alphastock.marketdata import cycle,_pool_raw
from alphastock.wavegrammar import classify,analyze
from test_providers_learning import sample

class Response:
    def __init__(self,p):self.p=p
    def raise_for_status(self):pass
    def json(self):return self.p

class TestMarketData(unittest.TestCase):
    def test_pool_quality(self):
        d=date(2024,1,2)
        rows,meta=_pool_raw("getTopicZTPool",d,lambda *a,**kw:Response({"rc":0,"data":{"qdate":20240102,"tc":1,"pool":[{"c":"600519"}]}}))
        self.assertEqual(meta["count"],1)
        with self.assertRaises(ValueError): _pool_raw("getTopicZTPool",d,lambda *a,**kw:Response({"rc":0,"data":{"qdate":20240101,"tc":0,"pool":[]}}))
        with self.assertRaises(ValueError): _pool_raw("getTopicZTPool",d,lambda *a,**kw:Response({"rc":0,"data":{"qdate":20240102,"tc":3,"pool":[]}}))
    def test_cycle(self):
        values=[{"date":f"2024-01-0{i+1}","limit_up_count":10+i,"highest_board":2+i,"broken_rate":.5-i*.05} for i in range(5)]
        self.assertEqual(cycle(values)["phase"],"高热")
    def test_wave_families(self):
        def points(xs): return [{"price":p,"kind":"low" if i%2==0 else "high","pivot_date":f"2024-01-{i+1:02}","confirmed_at":f"2024-01-{i+2:02}"} for i,p in enumerate(xs)]
        self.assertIn("impulse",[x["family"] for x in classify(points([100,120,110,150,130,170]))])
        self.assertIn("zigzag",[x["family"] for x in classify(points([100,120,110,140]))])
        self.assertIn("flat",[x["family"] for x in classify(points([100,120,101,119]))])
        self.assertIn("triangle",[x["family"] for x in classify(points([100,140,110,135,115,130]))])
        self.assertEqual(len(analyze(sample("600519.SH"))["degrees"]),4)
