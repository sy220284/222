import unittest
from datetime import date
from alphastock.universe import validate_snapshot,baostock_members
from alphastock.factor_lab import research,expressions
from test_providers_learning import sample

class TestUniverse(unittest.TestCase):
    def test_snapshot(self):
        a={"as_of":"2024-06-28","effective_date":"2024-06-10","source":"fixture","expected_count":2,"members":["600519.SH","000001.SZ"]}
        self.assertEqual(len(validate_snapshot(a)),2)
        with self.assertRaises(ValueError):validate_snapshot({**a,"effective_date":"2024-07-01"})
        with self.assertRaises(ValueError):validate_snapshot({**a,"members":["600519.SH"]})
    def test_lab_isolated(self):
        u=[sample("600519.SH"),sample("000001.SZ",2),sample("000858.SZ",4)]
        s=u[0]
        r=research(u,s.bars[159].day,s.bars[209].day,s.as_of,horizon=5,budget=15)
        self.assertEqual(r["coverage"]["mode"],"static_research_universe")
        self.assertTrue(r["selected"])
        self.assertLessEqual(len(r["candidates"]),15)
        self.assertEqual(len(expressions()),40)
