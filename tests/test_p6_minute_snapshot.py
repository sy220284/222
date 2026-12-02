import unittest
from datetime import date,datetime,time,timedelta
from dataclasses import replace
from alphastock.domain import Series,Bar
from alphastock.minute_snapshot import aggregate_snapshot

class TestMinuteSnapshot(unittest.TestCase):
    def test_boundary_volume_counted_but_not_traded(self):
        d=date(2024,3,28);rows=[]
        for start in (time(9,30),time(13)):
            for i in range(1,121):
                rows.append({"symbol":"000001","exchange":"SZ","timestamp":datetime.combine(d,start)+timedelta(minutes=i),
                             "open":10.0,"high":10.0,"low":10.0,"close":10.0,"volume":100,"turnover":1000.0})
        rows.append({**rows[0],"timestamp":datetime.combine(d,time(9,30)),"volume":200,"turnover":2000.0})
        b=Bar(d,10,10,10,10,24200,False,11,9,amount=242000)
        raw=Series("000001.SZ","raw",d,"fixture",(b,))
        bars,audit=aggregate_snapshot(raw.ticker,rows,raw,[d],"fixture")
        self.assertTrue(audit["strict_pass"]);self.assertEqual(len(bars),48)
        self.assertEqual(sum(x.volume for x in bars),24000)
        self.assertEqual(audit["days"][0]["boundary_volume"],200)
        bad=replace(raw,bars=(replace(b,volume=24000),))
        _,audit=aggregate_snapshot(raw.ticker,rows,bad,[d],"fixture")
        self.assertFalse(audit["strict_pass"])
        with self.assertRaises(ValueError):aggregate_snapshot(raw.ticker,rows[1:],raw,[d],"fixture")
