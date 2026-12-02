import unittest,json,shutil,subprocess
from pathlib import Path
from datetime import date,timedelta
from alphastock.domain import Bar,Series
from alphastock.wavegrammar import classify
from alphastock.multiscale import structure,analyze_scales
from alphastock.wave_research import hierarchy,validate_targets,calibrate
from alphastock.go_stock import divergence
from alphastock.stock_profile import resonance

def sample(prices,asset="stock",ticker="600519.SH"):
    bars=tuple(Bar(date(2020,1,1)+timedelta(days=i),p,p,p,p,100+i) for i,p in enumerate(prices))
    return Series(ticker,"raw" if asset=="index" else "hfq",bars[-1].day,"fixture",bars,asset_type=asset)

def pivots(prices):
    return [{"kind":"low" if i%2==0 else "high","price":p,"pivot_date":str(date(2020,1,1)+timedelta(days=i*2)),"confirmed_at":str(date(2020,1,2)+timedelta(days=i*2))} for i,p in enumerate(prices)]

class P3Tests(unittest.TestCase):
    def test_wave_geometry(self):
        for prices,family,subtype in [
            ([100,120,110,150,130,170],"impulse","standard"),
            ([100,120,110,150,130,145],"impulse","truncated_fifth_candidate"),
            ([100,140,115,148,130,153],"diagonal","contracting"),
            ([100,140,110,135,115,130],"triangle","contracting"),
            ([100,120,98,125],"flat","expanded"),
            ([100,120,98,115],"flat","running_candidate"),
            ([100,120,110,130,115,135,125,145,130,150,140,160],"combination","triple_three_candidate")]:
            self.assertIn((family,subtype),[(c["family"],c["subtype"]) for c in classify(pivots(prices))],prices)
        self.assertFalse(any(c["family"]=="impulse" for c in classify(pivots([100,140,130,145,142,180]))))
    def test_invalidation_never_resurrects_and_direction(self):
        # Synthetic pivots anchored at first, second, third bars; after wave 2 the
        # upward target cannot survive a breach below that pivot and a rebound.
        s=sample([100,130,110,116,109,120])
        p=[{"kind":k,"price":v,"pivot_date":str(s.bars[i].day),"confirmed_at":str(s.bars[i+1].day)} for i,k,v in [(0,"low",100),(1,"high",130),(2,"low",110)]]
        r=next(c for c in structure(s,.05,p) if c["pattern"]=="standard_impulse" and c["completed_pivots"]==2)
        self.assertEqual(r["invalidation_side"],"below")
        self.assertTrue(r["invalidated"]);self.assertEqual(r["first_invalidation_day"],str(s.bars[4].day))
        a=sample([100,130,123])
        p=[{"kind":"low","price":100,"pivot_date":str(a.bars[0].day),"confirmed_at":str(a.bars[1].day)},{"kind":"high","price":130,"pivot_date":str(a.bars[1].day),"confirmed_at":str(a.bars[2].day)}]
        r=structure(a,.05,p)[0]
        self.assertEqual(r["target_direction"],"down");self.assertEqual(r["invalidation_side"],"below")
    def test_recursive_boundaries(self):
        s=sample([100,110,103,120,112,130,118,145,132,155,130,100,115,90,110,85,120]*8)
        h=hierarchy(s)
        self.assertTrue(h["segments"])
        def verify(seg):
            for p in seg["children"]:
                self.assertLessEqual(p["confirmed_at"],seg["known_at"])
                self.assertTrue(seg["start"]["pivot_date"]<=p["pivot_date"]<=seg["end"]["pivot_date"])
            for sub in seg["subsegments"]:
                self.assertLess(sub["coarse_threshold"],seg["coarse_threshold"])
                self.assertLessEqual(sub["known_at"],seg["known_at"]);verify(sub)
        for seg in h["segments"]:verify(seg)
    def test_incomplete_periods_and_index_alignment(self):
        s=sample([100+i%7 for i in range(90)])
        b=sample([200+i%5 for i in range(90)],"index","000001.SH")
        r=analyze_scales(s,b,b)
        for k in ("week","month"):
            self.assertEqual(r["scales"][k]["bars"]-1,r["scales"][k]["confirmed_periods"])
        self.assertGreater(r["resonance_detail"]["market"]["periods"]["week"]["samples"],0)
        self.assertEqual(r["resonance_detail"]["market"]["periods"]["day"]["samples"],60)
    def test_calibration_dated_split(self):
        s=sample([100,112,105,130,121,150,140,115,120,105,112,95,108,100]*60)
        cut=s.bars[420].day
        r=calibrate(s,.05,5,cut,5)
        self.assertGreater(r["calibration_events"],0);self.assertGreater(r["test_events"],0)
        self.assertGreater(r["baseline_blocks"],0)
        self.assertLessEqual(r["independent_test"]["count"],r["tested"])
        for p in r["predictions"]:
            self.assertGreater(p["known_at"],str(cut));self.assertGreater(p["end"],p["known_at"])
        a=validate_targets(s,.05,5,end=cut)
        self.assertTrue(all(e.get("end",str(cut))<=str(cut) for e in a["events"]))
    @unittest.skipUnless(shutil.which("node"),"Node needed for direct source comparison")
    def test_divergence_native(self):
        prices=[10,12,10,9,10,14,11,8,10,15,12,7,10,13,10,8,10]
        vals=[50,80,50,20,50,70,50,30,50,60,50,40,50,50,50,45,50]
        s=sample(prices);ds=[v.day for v in s.bars]
        ref=(Path(__file__).resolve().parents[1]/"alphastock/vendor/go_stock_reference.mjs").as_uri()
        script="import {divergenceValues} from "+json.dumps(ref)+";const [p,v]=JSON.parse(process.argv[1]);console.log(JSON.stringify(divergenceValues(p,v,{pivotLen:1,maxRange:60})));"
        native=json.loads(subprocess.check_output(["node","--input-type=module","-e",script,json.dumps([prices,vals])],text=True))
        out=divergence(prices,vals,ds,1)
        for side in ("bullish","bearish"):
            self.assertEqual([{k:v for k,v in x.items() if k not in ("direction","known_at")} for x in out if x["direction"]==side],native[side])
        for n in range(3,len(prices)+1):
            self.assertEqual([x for x in out if x["known_at"]<=str(ds[n-1])],divergence(prices[:n],vals[:n],ds[:n],1))

    def test_role_based_subdivision(self):
        from alphastock.wavegrammar import assess_subdivision
        p=pivots([100,120,110,150,130,170])
        c=classify(p)[0]
        x=assess_subdivision(c,[p,p],1)
        self.assertEqual([v["role"] for v in x["legs"]],["motive","corrective","motive","corrective","motive"])
        self.assertEqual(x["status"],"unresolved")
        self.assertTrue(all(v["known_at"]==c["known_at"] for v in x["legs"]))

    def test_known_suspension_not_daily_return(self):
        from dataclasses import replace
        from alphastock.analysis import behavior,relative
        from alphastock.stock_profile import profile
        from alphastock.screening import screen
        full=sample([100,101,102,200,202,204,206])
        gap=full.bars[2].day
        s=replace(full,bars=full.bars[:2]+full.bars[3:],missing_suspended_sessions=(gap,))
        base=replace(s,ticker="000001.SH",basis="raw",asset_type="index")
        result=behavior(s)
        self.assertEqual(result["return_samples"],4)
        self.assertEqual(result["excluded_suspension_intervals"],1)
        self.assertLess(result["daily_volatility"],.001)
        self.assertEqual(relative(s,base,5)["samples"],4)
        self.assertEqual(resonance(s,base)["market"]["periods"]["day"]["samples"],4)
        self.assertEqual(profile(s)["overnight_gap"]["count"],4)
        explicit=replace(full,bars=full.bars[:2]+(replace(full.bars[2],suspended=True),)+full.bars[3:])
        self.assertEqual(behavior(explicit)["excluded_suspension_intervals"],2)
        long=sample([100+i for i in range(70)])
        gap=long.bars[30].day
        long=replace(long,bars=long.bars[:30]+long.bars[31:],missing_suspended_sessions=(gap,))
        self.assertEqual(screen([long])["excluded"][0]["reason"],"SUSPENSION_IN_MOMENTUM_WINDOW")
        self.assertGreater(profile(long)["breakout_10bar"]["excluded_suspension_windows"],0)

    def test_period_aggregation_preserves_suspension_and_nested_reveal_dates(self):
        from dataclasses import replace
        from alphastock.multiscale import aggregate
        from alphastock.stock_profile import resonance
        full=sample([100+(i%13)*3 for i in range(120)])
        base=replace(full,ticker="000001.SH",basis="raw",asset_type="index")
        d=full.bars[25].day
        explicit=replace(full,bars=full.bars[:25]+(replace(full.bars[25],suspended=True),)+full.bars[26:])
        missing=replace(full,bars=full.bars[:25]+full.bars[26:],missing_suspended_sessions=(d,))
        self.assertEqual(aggregate(missing,"week").missing_suspended_sessions,(d,))
        normal=resonance(full,base)["market"]["periods"]["week"]["samples"]
        for altered in (explicit,missing):
            self.assertLess(resonance(altered,base)["market"]["periods"]["week"]["samples"],normal)
        result=analyze_scales(full)
        found=[]
        def walk(value):
            if isinstance(value,list):
                for v in value:walk(v)
            elif isinstance(value,dict):
                for k in ("known_at","confirmed_at"):
                    if "period_"+k in value:
                        self.assertGreater(value[k],value["period_"+k]);found.append(k)
                for v in value.values():walk(v)
        walk(result["scales"]["week"])
        self.assertTrue(found)
