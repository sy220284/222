import unittest,tempfile
from datetime import date,datetime,timezone,timedelta
from contextlib import closing
from alphastock.data_cache import init,fetch
from alphastock.evidence import connect
from alphastock.p1data import coverage,security_basic,quote
class TestP1Data(unittest.TestCase):
    def test_cache_and_failure(self):
        with tempfile.TemporaryDirectory() as td,closing(connect(td+"/a.db")) as db:
            init(db);t=datetime(2024,1,1,tzinfo=timezone.utc);q={"provider":"x","day":"2024-01-01"}
            a=fetch(db,q,lambda:{"rows":[1]},now=t)
            self.assertFalse(a["cache_hit"])
            self.assertTrue(fetch(db,q,lambda:self.fail("network"),now=t+timedelta(seconds=1))["cache_hit"])
            with self.assertRaises(ValueError):fetch(db,q,lambda:(_ for _ in ()).throw(ValueError("provider failed")),refresh=True,now=t)
            self.assertFalse(fetch(db,{**q,"provider":"y"},lambda:{"rows":[2]},now=t)["cache_hit"])
    def test_coverage(self):
        a={"as_of":"2024-01-02","rows":[{"symbol":"600519.SH","trading":True},{"symbol":"000001.SZ","trading":True}]}
        b={"as_of":a["as_of"],"rows":[{"symbol":"600519.SH","status":"priced"},{"symbol":"920982.BJ","status":"priced"}]}
        r=coverage(a,b)["markets"]
        self.assertEqual(r["SH"]["coverage"],1)
        self.assertEqual(r["SZ"]["missing"],["000001.SZ"])
        self.assertIsNone(r["BJ"]["coverage"])
    def test_quote_missing_timestamp(self):
        class Fake:
            def tencent_quote(self,tickers):return {tickers[0]:{"price":10}}
        with self.assertRaises(ValueError):quote(["600519.SH"],Fake())

    def test_package_series_coverage(self):
        from alphastock.p1data import package_series
        d=date(2024,6,27);e=date(2024,6,28)
        row={"symbol":"920982.BJ","status":"priced","open":10,"high":11,"low":9,"close":10,"volume_shares":100,"amount_cny":1000}
        s,r=package_series("920982.BJ",d,e,[d,e],lambda day:{"as_of":str(day),"basis":"raw","rows":[row] if day==d else []})
        self.assertEqual(s.bars[0].volume,100)
        self.assertEqual(r["coverage"],.5)
        self.assertEqual(r["unknown_sessions"],[str(e)])
        self.assertEqual(s.missing_suspended_sessions,())
