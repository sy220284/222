import tempfile,unittest
from datetime import date,timedelta
from alphastock.domain import Bar,Series
from alphastock.workspace import Workspace
from alphastock.contracts import invoke

class DailyWindowTests(unittest.TestCase):
    def test_exact_snapshot_range_and_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp);d=date(2024,1,1)
            def series(prices):
                return Series("600519.SH","hfq",d+timedelta(days=len(prices)-1),"fixture",tuple(
                    Bar(d+timedelta(days=i),p,p,p,p,1000,False) for i,p in enumerate(prices)))
            w.save([series([10,11,12,13])])
            args={"ticker":"600519.SH","basis":"hfq","start":"2024-01-02","as_of":"2024-01-03"}
            out=invoke(w,"daily-window",args)
            self.assertEqual(out["storage"],"parquet-v1")
            self.assertEqual([r["close"] for r in out["rows"]],[11,12])
            w.save([series([20,21,22,23])])
            self.assertEqual([r["close"] for r in invoke(w,"daily-window",args)["rows"]],[21,22])
            self.assertEqual(invoke(w,"daily-window",{**args,"snapshot_digest":out["snapshot_digest"]}),out)
            with self.assertRaises(ValueError):invoke(w,"daily-window",{**args,"ticker":"000001.SZ","snapshot_digest":out["snapshot_digest"]})

    def test_averages_match_full_chart_and_legacy_with_bounded_warmup(self):
        from alphastock.service import Workbench
        from alphastock import evidence
        from contextlib import closing
        from hashlib import sha256
        from dataclasses import replace
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp);d=date(2024,1,1)
            s=Series("600519.SH","hfq",d+timedelta(days=79),"fixture",tuple(
                Bar(d+timedelta(days=i),10+i/100,10+i/100,10+i/100,10+i/100,1000,False)
                for i in range(80)))
            w.save([s])
            args={"ticker":s.ticker,"start":str(d+timedelta(days=60)),"as_of":str(d+timedelta(days=65))}
            full=Workbench({s.ticker:s}).analyze(s.ticker)["chart"]
            out=invoke(w,"daily-window",args)
            self.assertEqual(len(out["rows"]),6)
            for a,b in zip(out["rows"],full[60:66],strict=True):
                self.assertEqual(a["trade_date"],b["day"])
                for n in (5,20,60):self.assertEqual(a[f"ma{n}"],b[f"ma{n}"])
            self.assertIsNotNone(out["rows"][0]["ma60"])
            early=invoke(w,"daily-window",{**args,"start":str(d),"as_of":str(d+timedelta(days=5))})
            self.assertIsNone(early["rows"][3]["ma5"])
            self.assertIsNotNone(early["rows"][4]["ma5"])
            self.assertIsNone(early["rows"][-1]["ma20"])
            # Independent inline representation of identical prices must use
            # the same indicator contract.
            payload=evidence.series_payload(replace(s,source="legacy"))
            body=evidence.canonical({"kind":"series","value":payload})
            digest=sha256(body.encode()).hexdigest()
            with closing(evidence.connect(w.path)) as db,db:
                db.execute("INSERT INTO evidence VALUES(?,?,?,?)",(digest,"series","legacy",body))
            legacy=invoke(w,"daily-window",{**args,"snapshot_digest":digest})
            self.assertEqual(legacy["storage"],"legacy-inline")
            self.assertEqual(legacy["rows"],out["rows"])
            w.save([replace(s,source="new",bars=tuple(replace(b,open=b.open*2,high=b.high*2,low=b.low*2,close=b.close*2) for b in s.bars))])
            self.assertEqual(invoke(w,"daily-window",{**args,"snapshot_digest":out["snapshot_digest"]}),out)
