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
