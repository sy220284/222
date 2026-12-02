import unittest
from datetime import date
from alphastock.baostock_dividends import parse_dividends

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
