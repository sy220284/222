import unittest
from datetime import date,timedelta,datetime
from zoneinfo import ZoneInfo
from alphastock.p4_ths import pool,streaks
class THSTests(unittest.TestCase):
    def test_exact_streak(self):
        d=date(2024,6,28);days=[d-timedelta(days=i) for i in reversed(range(4))]
        members=[["b"],["a","b"],["a"],["a","c"]]
        def load(kind,day):return [{"symbol":x} for x in members[days.index(day)]],{}
        self.assertEqual(streaks(d,days,load),{"a":3,"c":1})
    def test_unclosed_left(self):
        d=date(2024,6,28)
        with self.assertRaises(ValueError):streaks(d,[d-timedelta(days=1),d],lambda k,x:([{"symbol":"a"}],{}))
    def test_timestamp_and_pagination(self):
        d=date(2024,6,28)
        stamp=datetime(2024,6,28,10,tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()
        row={"code":"600519","latest":11,"change_rate":10,"first_limit_up_time":stamp}
        def source(url,**kw):return {"status_code":0,"data":{"date":"20240628","page":{"total":1},"info":[row]}}
        r,m=pool("sealed",d,source)
        self.assertEqual(m["declared_total"],1)
        with self.assertRaises(ValueError):pool("sealed",d-timedelta(days=1),source)
    def test_dated_empty(self):
        d=date(2024,6,28)
        r,m=pool("broken",d,lambda u,**kw:{"status_code":0,"data":{"date":"20240628","page":{"total":0},"info":[]}})
        self.assertEqual(r,[])
        with self.assertRaises(ValueError):pool("broken",d,lambda u,**kw:{"status_code":0,"data":{"page":{"total":0},"info":[]}})
