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
