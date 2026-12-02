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

    def test_bse_mapping_and_adjustment_anchor(self):
        from alphastock.p1data import canonical_bse,sina_adjust
        from alphastock.domain import Bar,Series
        from alphastock.vendor.bse_codes import legacy_to_current
        self.assertEqual(len(legacy_to_current()),248)
        self.assertEqual(canonical_bse("870726.BJ"),"920926.BJ")
        d=date(2024,1,2);e=date(2024,1,3)
        s=Series("600519.SH","raw",e,"fixture",(Bar(d,10,10,10,10,100),Bar(e,5,5,5,5,100)))
        class Fake:
            def sina_adjust_factor(self,*args):return [{"date":"1900-01-01","factor":1},{"date":str(e),"factor":2},{"date":"2025-01-01","factor":4}]
            def apply_adjust(self,rows,factors,kind):
                out=[]
                for r in rows:
                    factor=max((f for f in factors if f["date"]<=r["date"]),key=lambda f:f["date"])["factor"]
                    out.append({**r,**{k:r[k]*factor for k in ("open","high","low","close")},"adj_factor":factor})
                return out
        q=sina_adjust(s,"qfq",Fake())
        self.assertEqual([b.close for b in q.bars],[5,5])
        self.assertEqual([b.close for b in s.bars],[10,5])

    def test_calendar_and_partial_workspace(self):
        from alphastock.providers import calendar
        from alphastock.workspace import Workspace
        from alphastock.domain import Bar,Series
        from unittest.mock import patch
        from test_providers_learning import Frame
        d=date(2024,1,2);e=date(2024,1,3)
        class Fake:
            def calendar_trade_date_hist_sina(self):return Frame([{"trade_date":str(d)},{"trade_date":str(e)}])
        self.assertEqual(calendar(d,e,Fake()),[d,e])
        s=Series("600519.SH","raw",e,"fixture",(Bar(d,10,10,10,10,100),))
        with tempfile.TemporaryDirectory() as td:
            w=Workspace(td)
            with patch("alphastock.providers.calendar",return_value=[d,e]),patch("alphastock.data_service.baostock_series",return_value=s):
                r=w.dispatch("fetch_daily",{"ticker":s.ticker,"provider":"baostock","start":str(d),"as_of":str(e),"basis":"raw"})
            self.assertFalse(r["activated"])
            self.assertEqual(w.catalog(),[])
            self.assertEqual(r["coverage"]["unknown_sessions"],[str(e)])
