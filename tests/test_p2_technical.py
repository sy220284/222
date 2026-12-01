import importlib.util,unittest
from datetime import date,timedelta
from alphastock.domain import Bar,Series
from alphastock.technical import technical_snapshot

@unittest.skipUnless(importlib.util.find_spec("numpy") and importlib.util.find_spec("pandas"),"technical extra unavailable")
class TechnicalTests(unittest.TestCase):
    def make(self,n=90,volume=100):
        bars=tuple(Bar(date(2024,1,1)+timedelta(days=i),10+i*.1,11+i*.1,9+i*.1,10+i*.1,volume,amount=(10+i*.1)*volume) for i in range(n))
        return Series("600519.SH","raw",bars[-1].day,"fixture",bars)
    def test_prefix_reference(self):
        from statistics import mean,pstdev
        from alphastock.vendor.dsa_quant_factors import compute_quant_factors
        import pandas as pd
        s=self.make()
        for n in (1,8,14,19,20,21,27,28,60,61,90):
            sub=s.prefix(s.bars[n-1].day)
            a=technical_snapshot(sub);b=technical_snapshot(Series(s.ticker,s.basis,sub.as_of,s.source,s.bars[:n]))
            self.assertEqual(a,b)
            if n<20:
                self.assertIsNone(a["factors"]["boll_mid"]);continue
            x=[v.close for v in sub.bars[-20:]]
            self.assertAlmostEqual(a["factors"]["boll_mid"],mean(x))
            self.assertAlmostEqual(a["factors"]["boll_upper"],mean(x)+2*pstdev(x))
            self.assertAlmostEqual(a["raw_vwap20"]["value"],mean(x))
            q=compute_quant_factors(pd.DataFrame([{"open":v.open,"high":v.high,"low":v.low,"close":v.close,"volume":v.volume} for v in sub.bars]),s.ticker)
            self.assertAlmostEqual(a["factors"]["kdj_k"],q.kdj_k)
            self.assertAlmostEqual(a["basic"]["ma20"],mean(x))
            if n<28:self.assertIsNone(a["factors"]["adx_14"])
    def test_zero_volume(self):
        a=technical_snapshot(self.make(volume=0))
        self.assertIsNone(a["factors"]["vwap_typical_proxy20"])
        self.assertIsNone(a["factors"]["obv"])
        self.assertIsNone(a["raw_vwap20"]["value"])
        self.assertIsNone(a["factors"]["quant_composite_score"])
    def test_workspace_route(self):
        import tempfile
        from alphastock.workspace import Workspace
        s=self.make()
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp,raw={s.ticker:s})
            a=w.dispatch("technical",{"ticker":s.ticker,"basis":"raw"})
            self.assertEqual(a["factors"]["bars_analyzed"],90)
            self.assertIn("run_id",a)

import json,subprocess,shutil
from pathlib import Path
from datetime import date,timedelta
from alphastock.domain import Bar
from alphastock.go_stock import candle_patterns,distribution,history

@unittest.skipUnless(shutil.which("node"),"native JavaScript reference requires Node")
class GoStockReferenceTests(unittest.TestCase):
    def test_native_reference(self):
        bars=tuple(Bar(date(2024,1,1)+timedelta(days=i),o,max(o,c)+.3,min(o,c)-.3,c,100+i,amount=(o+c)/2*(100+i)) for i,(o,c) in enumerate([(10,9),(8.9,8.8),(9,10),(10.2,10.5),(10.4,11),(10.8,11.5),(11.7,10.3),(10.4,10.6)]))
        turn=[2+i*.1 for i in range(len(bars))]
        rows=[{"open":b.open,"high":b.high,"low":b.low,"close":b.close,"volume":b.volume,"amount":b.amount,"turnoverRate":t} for b,t in zip(bars,turn)]
        ref=(Path(__file__).resolve().parents[1]/"alphastock/vendor/go_stock_reference.mjs").as_uri()
        script="import {candlePatternsValues,calcChipDistribution} from "+json.dumps(ref)+";const r=JSON.parse(process.argv[1]);console.log(JSON.stringify({p:candlePatternsValues(...['open','high','low','close'].map(k=>r.map(x=>x[k]))),d:calcChipDistribution(r,50)}));"
        native=json.loads(subprocess.check_output(["node","--input-type=module","-e",script,json.dumps(rows)],text=True))
        p=candle_patterns(bars)
        for side in ("bullish","bearish"):
            self.assertEqual([{"idx":x["idx"],"name":x["name"]} for x in p if x["direction"]==side],native["p"][side])
        d=distribution(bars,turn)
        self.assertEqual(d["items"],native["d"]["items"])
        self.assertEqual(d["avg_cost"],native["d"]["avgCost"])
        self.assertEqual(d["profit_ratio"],native["d"]["profitRatio"])
        self.assertEqual(history(bars,turn)[:-1],history(bars[:-1],turn[:-1]))
        self.assertEqual([x for x in p if x["idx"]<len(bars)-1],candle_patterns(bars[:-1]))
