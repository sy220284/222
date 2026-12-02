import unittest
from alphastock.financial_analysis import calculate,FUNCTIONS
from alphastock.vendor.vibe_calc import contracts
from alphastock.vendor.vibe_chokepoint import load_table,classify_text,scan_chokepoints
from alphastock.vendor.vibe_financial import completeness

class NativeAnalysisTests(unittest.TestCase):
    def test_all_contracts_mapped(self):
        self.assertEqual(set(FUNCTIONS),set(contracts.ARG_KINDS))
    def test_pe_and_missing_quarter(self):
        r=calculate("pe_ttm_from_parts",{"total_market_cap":100,"cap_unit":"亿元","ttm_profit":5,"profit_unit":"亿元"})["result"]
        self.assertEqual(r["value"],20)
        q=calculate("quarterize",{"cumulative":[{"period":"2024-03-31","value":10},{"period":"2024-09-30","value":50}],"money":True})["result"]
        self.assertIsNone(q["details"]["series"][-1]["value"])
        with self.assertRaises(ValueError):calculate("ratio",{"numerator":True,"denominator":1})
    def test_negation_and_new_action(self):
        t=load_table()
        self.assertNotIn("扩产",classify_text("关于终止(部分)扩产项目",t))
        self.assertIn("扩产",classify_text("终止原扩产方案、启动新扩产",t))
        self.assertIn("涨价",classify_text("A 提价,B 承诺不涨价",t))
        self.assertNotIn("认证导入",classify_text("未通过客户认证",t))
    def test_dedup_and_missing(self):
        t=load_table()
        e={"id":"one","script":"announcements","field":"announcement_title","date":"2024-01-01","value":"关于扩产的公告","link":"https://example.org/1"}
        result=scan_chokepoints([e,{**e,"id":"two","script":"news","field":"news_title","value":"某公司:关于扩产的公告"}],t)
        self.assertEqual(result["by_category"]["扩产"],1)
        self.assertEqual(result["hits"][0]["duplicates"],["two"])
        out={"missing":[],"evidence":[]};completeness(out,["2024-03-31"],8)
        self.assertEqual(len(out["missing"]),4)
