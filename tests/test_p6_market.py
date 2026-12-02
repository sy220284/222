import unittest
from datetime import date
from dataclasses import replace
from alphastock.p6_market import daily_pair,minutes
from alphastock.domain import Bar,Series

class TestP6Market(unittest.TestCase):
    def test_rule_assumption_is_explicit_and_conflicts_fail(self):
        d=date(2024,1,2);t="600519.SH"
        a=Series(t,"hfq",d,"fixture",(Bar(d,10,10,10,10,100,False),))
        r={"code":"sh.600519","date":str(d),"open":"10","high":"10","low":"10","close":"10","volume":"100","amount":"1000","preclose":"10","tradestatus":"1","isST":"0","adjustflag":"3"}
        life={"symbol":t,"list_date":"2001-08-27","delist_date":None}
        raw,receipt=daily_pair(t,[r],a,[d],life)
        self.assertTrue(receipt["not_exchange_observed"])
        self.assertEqual(raw.bars[0].limit_up,11)
        with self.assertRaises(ValueError):daily_pair(t,[{**r,"high":"12"}],a,[d],life)
        with self.assertRaises(ValueError):daily_pair(t,[r],a,[d],{**life,"list_date":"2023-12-29"})
        with self.assertRaises(ValueError):minutes(t,[],raw,[d])

    def test_cross_source_audit_does_not_weaken_strict_gate(self):
        from datetime import datetime,timedelta
        from alphastock.minute import CN
        from alphastock.p6_market import SOURCE,minute_coverage_audit
        d=date(2024,1,2);t="000001.SZ"
        raw=Series(t,"raw",d,SOURCE,(Bar(d,10,10,10,10,4700,False,11,9,amount=47000),))
        rows=[]
        for hour,minute in ((9,30),(13,0)):
            start=datetime(2024,1,2,hour,minute,tzinfo=CN)
            for i in range(1,25):
                end=start+timedelta(minutes=5*i)
                rows.append({"code":"sz.000001","date":str(d),"adjustflag":"3","time":end.strftime("%Y%m%d%H%M%S")+"000",
                             "open":"10","high":"10","low":"10","close":"10","volume":"100","amount":"1000"})
        package={"as_of":str(d),"basis":"raw","source":"TDX daily package via a-stock-data",
                 "rows":[{"symbol":t,"day":str(d),"status":"priced","volume_shares":4700,"amount_cny":47000,
                          "open":10,"high":10,"low":10,"close":10}]}
        out=minute_coverage_audit(t,rows,raw,[d],{d:package})
        self.assertFalse(out["strict_full_day_pass"])
        self.assertEqual(out["days"][0]["minute_minus_daily_shares"],100)
        self.assertTrue(out["days"][0]["daily_tdx_match"])
        with self.assertRaises(ValueError):minutes(t,rows,raw,[d])

    def test_equal_shares_cannot_hide_amount_or_price_conflict(self):
        from datetime import datetime,timedelta
        from alphastock.minute import CN
        from alphastock.p6_market import SOURCE,minute_coverage_audit
        d=date(2024,1,2);t="000001.SZ"
        raw=Series(t,"raw",d,SOURCE,(Bar(d,10,10,10,10,4800,False,11,9,amount=48000),))
        rows=[]
        for hour,minute in ((9,30),(13,0)):
            start=datetime(2024,1,2,hour,minute,tzinfo=CN)
            for i in range(1,25):
                end=start+timedelta(minutes=5*i)
                rows.append({"code":"sz.000001","date":str(d),"adjustflag":"3","time":end.strftime("%Y%m%d%H%M%S")+"000",
                             "open":"10","high":"10","low":"10","close":"10","volume":"100","amount":"1000"})
        package={"as_of":str(d),"basis":"raw","source":"TDX daily package via a-stock-data",
                 "rows":[{"symbol":t,"day":str(d),"status":"priced","volume_shares":4800,"amount_cny":48000,
                          "open":10,"high":10,"low":10,"close":10}]}
        self.assertEqual(len(minutes(t,rows,raw,[d])),48)
        self.assertTrue(minute_coverage_audit(t,rows,raw,[d],{d:package})["cross_source_full_day_match"])
        for field,changes in (("price_match",{"high":"10.1"}),("amount_match",{"open":"10.1","high":"10.1","close":"10.1","amount":"1010"})):
            bad=[{**rows[0],**changes},*rows[1:]]
            audit=minute_coverage_audit(t,bad,raw,[d],{d:package})
            self.assertTrue(audit["cross_source_volume_match"])
            self.assertFalse(audit["strict_full_day_pass"])
            self.assertFalse(audit["days"][0][field])
            with self.assertRaises(ValueError):minutes(t,bad,raw,[d])
