import unittest
from alphastock.market_coverage import audit

def roster(d,names):
    return {"as_of":d,"source":"BaoStock:query_all_stock","rows":[{"symbol":t,"trading":True} for t in names]}
def pkg(d,names):
    return {"as_of":d,"source":"TDX daily package via a-stock-data","rows":[{"symbol":t,"status":"priced"} for t in names]}
class TestCoverage(unittest.TestCase):
    def test_survivorship_and_market_denominator(self):
        a="2022-01-04";b="2026-11-30"
        old=roster(a,["600519.SH","000001.SZ","300104.SZ"])
        later=roster(b,["600519.SH","000001.SZ","300750.SZ"])
        pairs=[(old,pkg(a,["600519.SH","300104.SZ","920982.BJ"])),(later,pkg(b,["600519.SH","000001.SZ","300750.SZ"]))]
        def life(t):return {"symbol":t,"source":"BaoStock:query_stock_basic","delist_date":"2022-06-01"}
        r=audit(pairs,later,life)
        self.assertEqual(r["union_symbols"],4)
        self.assertEqual(r["summary"]["SH"]["coverage"],1)
        self.assertEqual(r["summary"]["SZ"]["coverage"],.75)
        self.assertIsNone(r["summary"]["BJ"]["coverage"])
        self.assertEqual(r["confirmed_delisted_last_seen_priced"],1)
        self.assertFalse(r["full_market_model_coverage_proven"])
    def test_inconsistent_lifecycle_rejected(self):
        a="2022-01-04";b="2026-11-30"
        pairs=[(roster(a,["300104.SZ"]),pkg(a,["300104.SZ"]))]
        with self.assertRaises(ValueError):audit(pairs,roster(b,["600519.SH"]),lambda t:{"symbol":t,"source":"BaoStock:query_stock_basic","delist_date":"2020-01-01"})
