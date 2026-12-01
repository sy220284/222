import unittest
from datetime import date,timedelta
from alphastock.p4market import cycle,_price_match,_money,theme_tree
from alphastock.theme_metrics import weighted_focus,leader_gap,ladder_continuity
from alphastock.events import rotation

class P4MarketTests(unittest.TestCase):
    def test_prefix(self):
        d=date(2024,1,1)
        r=[{"date":str(d+timedelta(days=i)),"limit_up_count":10+i,"highest_board":i+1,"broken_rate":.5-i*.03} for i in range(12)]
        self.assertEqual(cycle(r[:5])["history"],cycle(r)["history"][:5])
    def test_historical_price(self):
        d=date(2024,6,28);p={"as_of":str(d),"source":"fixture","rows":[{"symbol":"600519.SH","status":"priced","close":11,"previous_close":10}]}
        self.assertEqual(_price_match([{"c":"600519","p":11000,"zdp":10}],p,d,"zt")["verified_rows"],1)
        with self.assertRaises(ValueError):_price_match([{"c":"600519","p":12000,"zdp":10}],p,d,"zt")
        with self.assertRaises(ValueError):_price_match([],p,d+timedelta(days=1),"zt")
    def test_missing_money(self):
        self.assertIsNone(_money({"a":1},{})["mean"])
        self.assertEqual(_money({"a":1,"b":2},{"a":.1})["coverage_rate"],.5)
    def test_weight(self):
        self.assertEqual(leader_gap({"a":5,"b":3}),2)
        self.assertEqual(ladder_continuity({"a":5,"b":3}),.5)
        self.assertAlmostEqual(weighted_focus([{"theme":"x","boards":2},{"theme":"y","boards":1}])["focus"],.8)
    def test_theme(self):
        s={"date":"2024-06-28","previous_date":"2024-06-27","sealed":[{"symbol":"600519.SH","boards":2,"industry":"白酒"}],"previous_boards":{"600519.SH":1},"broken":[],"limit_down":[]}
        r=theme_tree(s,{"as_of":s["date"],"source":"fixture","reasons":{}},{"as_of":s["previous_date"],"reasons":{}})
        self.assertEqual(r["status"],"unavailable")
        self.assertEqual(r["rows"],[])
    def test_rotation_alignment(self):
        a=[{"day":str(date(2024,1,1)+timedelta(days=i)),"close":i+1} for i in range(8)]
        with self.assertRaises(ValueError):rotation({"a":a,"b":a[:3]+a[4:]},a[-1]["day"],windows=(5,))

    def test_duplicate(self):
        d=date(2024,6,28);p={"as_of":str(d),"source":"fixture","rows":[{"symbol":"600519.SH","status":"priced","close":11,"previous_close":10}]}
        r={"c":"600519","p":11000,"zdp":10}
        with self.assertRaises(ValueError):_price_match([r,r],p,d,"zt")
    def test_mixed_market_lhb(self):
        from alphastock.marketdata import dragon_tiger
        class Source:
            def stock_lhb_detail_em(self,**kw):
                records=[{"代码":c,"上榜日":"2024-06-28","上榜原因":"x","龙虎榜净买额":1,"龙虎榜买入额":2,"龙虎榜卖出额":1,"龙虎榜成交额":3} for c in ("200002","300750")]
                class Frame:
                    empty=False
                    columns=records[0].keys()
                    def to_dict(self,mode):return records
                return Frame()
        r=dragon_tiger("300750.SZ",date(2024,6,28),date(2024,6,28),Source())
        self.assertEqual(len(r["rows"]),1)

    def test_unknown_down_theme(self):
        s={"date":"2024-06-28","previous_date":"2024-06-27","sealed":[{"symbol":"600519.SH","boards":2}],"previous_boards":{"600519.SH":1},"broken":[],"limit_down":None}
        r=theme_tree(s,{"as_of":s["date"],"source":"fixture","reasons":{"600519.SH":"消费复苏"}},{"as_of":s["previous_date"],"reasons":{"600519.SH":"消费复苏"}})
        self.assertIsNone(r["rows"][0]["limit_down_count"])
