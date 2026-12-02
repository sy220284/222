import unittest
from datetime import date,timedelta
from alphastock.domain import Bar,Series
from alphastock.data import CNEquity
from alphastock.analysis import kdj,adx,vwap_proxy
from alphastock.market import Pool,sentiment
from alphastock.screening import screen
from alphastock.waves import candidates
from alphastock.walkforward import walkforward

def s(prices,ticker="600519.SH",basis="hfq"):
    bars=tuple(Bar(date(2024,1,1)+timedelta(days=i),v,v,v,v,100000,False,v*1.1,v*.9) for i,v in enumerate(prices))
    return Series(ticker,basis,bars[-1].day,"test",bars)

class FakeCNE(CNEquity):
    def call(self,name,args):
        if name=="describe_lake": return {}
        return {"columns":["symbol","trade_date","open","high","low","close","volume","adj_open","adj_high","adj_low","adj_close","adj_is_exact","data_version"],"rows":[["600519.SH","2024-01-01",10,11,9,10,100,20,22,18,20,True,"v2"]],
                "adjust":"hfq","total":1,"returned":1,"offset":0,"truncated":False}

class TestIntegration(unittest.TestCase):
    def test_cne_adjustment(self):
        bar=FakeCNE("http://127.0.0.1:8788/mcp").bars("600519.SH","hfq",date(2024,1,1),date(2024,1,1)).bars[0]
        self.assertEqual(bar.close,20)
        self.assertEqual(bar.volume,100)
    def test_indicators(self):
        a=s(list(range(10,80)))
        self.assertAlmostEqual(adx(a.bars)["adx"],100)
        self.assertAlmostEqual(vwap_proxy(a.bars),69.5)
        self.assertGreater(kdj(a.bars)["k"],90)
    def test_wave(self):
        a=s([100,120,110,150,130,180,160])
        self.assertEqual(len(candidates(a)),1)
        self.assertEqual(candidates(a)[0]["known_at"],a.as_of.isoformat())
    def test_sentiment(self):
        a=Pool(date(2024,1,1),{"600519.SH":1},frozenset(),True,"fixture")
        b=Pool(date(2024,1,2),{"600519.SH":2},frozenset({"000001.SZ"}),True,"fixture")
        self.assertEqual(sentiment(a,b,{})["promotion"]["1"],1)
        self.assertIsNone(sentiment(a,b,{})["previous_limit_up_return"])
    def test_screen(self):
        a=s(list(range(10,80)));b=s([10]*70,"000001.SZ")
        self.assertEqual(screen([a,b])["picks"][0]["symbol"],a.ticker)
    def test_walkforward(self):
        p=list(range(10,80));raw=s(p,basis="raw");adj=s(p)
        result=walkforward(raw,adj,train=30,test=10,parameters=((5,20),(3,10)))
        self.assertEqual(len(result["folds"]),4)
        self.assertTrue(all(f["train_end"]<f["test_start"] for f in result["folds"]))
