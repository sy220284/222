import unittest
from datetime import date
from alphastock.baostock_dividends import parse_dividends
from alphastock.settlement import CorporateAction

class TestP6DividendProvider(unittest.TestCase):
    def test_requires_dates_amounts_and_previous_session(self):
        days=[date(2025,6,11),date(2025,6,12),date(2025,6,13)]
        r={"code":"sz.000001","dividOperateDate":"2025-06-12","dividRegistDate":"2025-06-11",
           "dividPlanDate":"2025-06-05","dividCashPsBeforeTax":"0.362","dividStocksPs":"0","dividReserveToStockPs":"0",
           "dividPayDate":"2025-06-12","dividStockMarketDate":""}
        a=parse_dividends("000001.SZ",[r],days)[0]
        self.assertEqual(a.cash_per_share,.362);self.assertEqual(a.record_day,days[0])
        for changes in ({"dividRegistDate":"2025-06-10"},{"dividCashPsBeforeTax":""},{"dividPayDate":""}):
            with self.assertRaises(ValueError):parse_dividends("000001.SZ",[{**r,**changes}],days)

    def test_missing_transfer_requires_explicit_issuer_evidence(self):
        days=[date(2025,6,11),date(2025,6,12),date(2025,6,13)]
        r={"code":"sz.000001","dividOperateDate":"2025-06-12","dividRegistDate":"2025-06-11",
           "dividPlanDate":"2025-06-05","dividCashPsBeforeTax":"0.362","dividStocksPs":"0","dividReserveToStockPs":"",
           "dividPayDate":"2025-06-12","dividStockMarketDate":""}
        with self.assertRaises(ValueError):parse_dividends("000001.SZ",[r],days)
        terms=CorporateAction(days[1],.362,1,"issuer notice",days[1],None,days[0])
        a=parse_dividends("000001.SZ",[r],days,(terms,))[0]
        self.assertEqual(a.share_multiplier,1);self.assertIn("issuer notice",a.source)
        with self.assertRaises(ValueError):parse_dividends("000001.SZ",[{**r,"dividStocksPs":"0.1","dividStockMarketDate":"2025-06-12"}],days,(terms,))
        with self.assertRaises(ValueError):parse_dividends("000001.SZ",[],days,(terms,))
