import unittest,importlib.util
from datetime import date,timedelta
from alphastock.domain import Bar
@unittest.skipUnless(importlib.util.find_spec("pandas") and importlib.util.find_spec("numpy"),"technical extra needed")
class ChipSpecialTests(unittest.TestCase):
    def test_native_seed_and_thresholds(self):
        from alphastock.chip_special import analyze
        a=Bar(date(2024,1,2),10,10,10,10,100)
        b=Bar(a.day+timedelta(days=1),100,100,100,100,100)
        r=analyze((a,b),(a,b),[1,1])
        self.assertLess(r["distribution"]["avg_cost"],12)
        self.assertEqual(r["summary"]["trapped_depth_label"],"轻度套牢")
        self.assertEqual(len(r["recent_history"]),2)
        self.assertLessEqual(r["distribution"]["cost_90"][0],r["distribution"]["cost_70"][0])
    def test_zero_turn_and_suspension(self):
        from alphastock.chip_special import analyze
        a=Bar(date(2024,1,2),10,10,10,10,100)
        b=Bar(a.day+timedelta(days=1),10,10,10,10,0,suspended=True)
        r=analyze((a,b),(a,b),[1,0])
        self.assertEqual(r["observed_trading_days"],1)
        self.assertIsNone(r["migration"])
        with self.assertRaises(ValueError):analyze((a,b),(a,b),[1,3])
