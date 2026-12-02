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
    def test_undefined_return_variance_and_recent_volume(self):
        from dataclasses import replace
        s=self.make(61)
        geometric=tuple(replace(b,open=2.**i,high=2.**i,low=2.**i,close=2.**i,amount=2.**i*b.volume) for i,b in enumerate(s.bars))
        a=technical_snapshot(replace(s,bars=geometric))
        self.assertIsNone(a["factors"]["sharpe_60"])
        stopped=tuple(replace(b,volume=0,amount=0) if i>=41 else b for i,b in enumerate(s.bars))
        a=technical_snapshot(replace(s,bars=stopped))
        self.assertIsNone(a["factors"]["obv_trend"])
        self.assertIsNone(a["factors"]["obv_divergence"])
        self.assertIsNone(a["factors"]["vwap_typical_proxy20"])
        self.assertIsNone(a["factors"]["quant_composite_score"])
    def test_inconsistent_raw_vwap(self):
        from dataclasses import replace
        s=self.make()
        bars=tuple(replace(b,amount=0) for b in s.bars)
        a=technical_snapshot(replace(s,bars=bars))
        self.assertIsNone(a["raw_vwap20"]["value"])
        self.assertEqual(a["raw_vwap20"]["status"],"inconsistent_raw_amount_or_volume")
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


@unittest.skipUnless(shutil.which("node"),"native JavaScript reference requires Node")
class IndicatorReferenceTests(unittest.TestCase):
    def test_all_prefix_values(self):
        from alphastock.analysis import sma,ema,rsi,atr,kdj,adx,vwap_proxy
        from alphastock.go_stock import rsi_sma
        from statistics import mean,pstdev
        from math import sin
        from alphastock.domain import Series
        bars=tuple(Bar(date(2024,1,1)+timedelta(days=i),10+i*.03+sin(i*.4),11+i*.03+sin(i*.4),9+i*.03+sin(i*.4),10+i*.03+sin(i*.4),100+i) for i in range(90))
        rows=[{"open":b.open,"high":b.high,"low":b.low,"close":b.close,"volume":b.volume} for b in bars]
        ref=(Path(__file__).resolve().parents[1]/"alphastock/vendor/go_stock_reference.mjs").as_uri()
        script="import * as m from "+json.dumps(ref)+";const r=JSON.parse(process.argv[1]);const [h,l,c,v]=['high','low','close','volume'].map(k=>r.map(x=>x[k]));console.log(JSON.stringify({ma:m.smaValues(c,20),ema:m.emaFinite(c,26),macd:m.macdBundle(c),boll:m.bollingerBands(c,20,2),rsi:m.rsiBundle(c,14),atr:m.atrValues(h,l,c,14),kdj:m.kdjBundle(h,l,c),vwap:m.vwapValues(h,l,c,v,20),mfi:m.mfiValues(h,l,c,v,14)}));"
        native=json.loads(subprocess.check_output(["node","--input-type=module","-e",script,json.dumps(rows)],text=True))
        x=[b.close for b in bars]
        def check(actual,expected):
            if expected is None:self.assertIsNone(actual)
            else:self.assertAlmostEqual(actual,expected,places=8)
        for i,b in enumerate(bars):
            check(sma(x,20)[i],native["ma"][i]);check(ema(x,26)[i],native["ema"][i])
            check(atr(bars)[i],native["atr"][i]);check(rsi_sma(x)[i],native["rsi"][i])
            check(vwap_proxy(bars[:i+1]),native["vwap"][i])
            k=kdj(bars[:i+1])
            for a,z in (("k","K"),("d","D"),("j","J")):check(k[a] if k else None,native["kdj"][z][i])
            from alphastock.analysis import indicators
            s=Series("600519.SH","raw",b.day,"fixture",bars[:i+1]);q=indicators(s)
            for a,z in (("macd_dif","dif"),("macd_dea","dea"),("macd_hist","hist")):check(q[a],native["macd"][z][i])
            check(q["boll_upper"],native["boll"]["upper"][i]);check(q["boll_lower"],native["boll"]["lower"][i])
            # Independent closed-form Wilder gain/loss; distinguishes rolling-SMA RSI.
            if i<14:self.assertIsNone(q["rsi14"])
            else:
                changes=[x[j]-x[j-1] for j in range(1,i+1)]
                def w(vals):return mean(vals[:14])*(13/14)**(i-14)+sum(vals[j]*(13/14)**(i-j-1)/14 for j in range(14,i))
                g,l=w([max(z,0) for z in changes]),w([max(-z,0) for z in changes])
                check(q["rsi14"],50 if g==l==0 else 100 if l==0 else 100-100/(1+g/l))
            if importlib.util.find_spec("numpy") and importlib.util.find_spec("pandas") and i>=27:
                a=technical_snapshot(s)
                for k,j in (("adx","adx_14"),("plus_di","plus_di_14"),("minus_di","minus_di_14")):check(a["basic"]["adx14"][k],a["factors"][j])
                check(a["factors"]["mfi_14"],native["mfi"][i])

class ChipBasisTests(unittest.TestCase):
    def test_split_cost_basis_and_prefix(self):
        from alphastock.chip_model import rebase_cost_bars,normalized_history
        d=date(2024,1,1)
        r=(Bar(d,10,10,10,10,100,amount=1000),Bar(d+timedelta(days=1),5,5,5,5,200,amount=1000))
        a=(Bar(d,10,10,10,10,100),Bar(d+timedelta(days=1),10,10,10,10,200))
        raw=Series("600519.SH","raw",r[-1].day,"fixture",r);hfq=Series(raw.ticker,"hfq",raw.as_of,"fixture",a)
        rebased=rebase_cost_bars(raw,hfq)
        self.assertEqual([b.close for b in rebased],[5,5]);self.assertEqual(rebased[0].amount,500)
        h=normalized_history(raw,hfq,[1,2],50)
        self.assertEqual(h[:1],normalized_history(raw.prefix(d),hfq.prefix(d),[1],50))
