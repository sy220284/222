import unittest,importlib.util
from dataclasses import replace
from alphastock.minute_strategy import _edge_rows,_orders,_configured_orders,UP
from test_minute_factor import bar

@unittest.skipUnless(importlib.util.find_spec("polars"),"intraday dependency")
class TestIntradayCompiler(unittest.TestCase):
    def test_shared_preset_and_configured_signal(self):
        d="2024-01-02"
        def point(a,b,p,volume=1000):
            return replace(bar(d,a,b,volume),open=p,high=p,low=p,close=p,amount=volume*p)
        bars=[point("09:30","09:31",10),point("09:31","09:32",9.9),point("09:32","09:33",10.2),point("09:33","09:34",10.3)]
        cond=[{"left":"price","op":"cross_up","right":"field:vwap"}]
        rows=list(_edge_rows(bars,{"buy":cond}))
        self.assertEqual([r["csgi_buy"] for b,r in rows],[False,False,True,False])
        hits,orders=_orders(bars,UP,None,100)
        hits2,orders2,_=_configured_orders(bars,{"buy_conditions":cond},100)
        self.assertEqual(orders,orders2)
        self.assertEqual(hits[0]["known_at"],hits2[0]["known_at"])
        self.assertEqual(hits[0]["known_at"],d+"T09:33:00+08:00")
    def test_no_crossing_over_unavailable_or_lunch(self):
        d="2024-01-02"
        bars=[bar(d,"09:30","09:31"),bar(d,"09:31","09:32",0),
              replace(bar(d,"09:32","09:33"),open=10.5,high=10.5,low=10.5,close=10.5,amount=10500),
              replace(bar(d,"13:00","13:01"),open=10.8,high=10.8,low=10.8,close=10.8,amount=10800)]
        cond=[{"left":"price","op":">","right":10.1}]
        self.assertFalse(any(r["csgi_buy"] for b,r in _edge_rows(bars,{"buy":cond})))
