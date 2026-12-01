import unittest
from datetime import date
from dataclasses import replace
from alphastock.data import _baostock_bar
from alphastock.learning import dataset
from alphastock.evidence import series_payload
from alphastock.workspace import restore
from test_providers_learning import sample

class TestSuspension(unittest.TestCase):
    def test_provider_status(self):
        row={"date":"2024-01-02","tradestatus":"0","open":"","high":"","low":"","close":"","volume":"","amount":""}
        self.assertEqual(_baostock_bar(row,"600519.SH"),(None,date(2024,1,2)))
        with self.assertRaisesRegex(ValueError,"交易日行情字段缺失"):_baostock_bar({**row,"tradestatus":"1"},"600519.SH")
    def test_label_purge_and_roundtrip(self):
        s=sample("600519.SH")
        gap=s.bars[100].day
        s=replace(s,bars=s.bars[:100]+s.bars[101:],missing_suspended_sessions=(gap,))
        self.assertEqual(restore(series_payload(s)),s)
        self.assertFalse(any(r["day"]<gap<=r["label_end"] for r in dataset([s],5)))
        self.assertEqual(s.prefix(s.bars[50].day).missing_suspended_sessions,())
