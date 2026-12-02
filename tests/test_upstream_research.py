import unittest,importlib.util
from datetime import date
from unittest.mock import patch
from tempfile import TemporaryDirectory
from alphastock.upstream_research import corporate,macro
from alphastock.workspace import Workspace

class RouteTests(unittest.TestCase):
    def test_workspace(self):
        with TemporaryDirectory() as td:
            w=Workspace(td)
            with patch("alphastock.upstream_research.corporate",return_value={"rows":[],"as_of":"2024-06-28"}) as f:
                r=w.dispatch("corporate-events",{"kind":"lockup","ticker":"600519.SH","start":"2024-01-01","as_of":"2024-06-28"})
                self.assertIn("run_id",r)
                f.assert_called_once_with("lockup","600519.SH",date(2024,1,1),date(2024,6,28),False)

@unittest.skipUnless(importlib.util.find_spec("pandas") and importlib.util.find_spec("requests"),"data extra required")
class NativeTests(unittest.TestCase):
    def test_forecast(self):
        from alphastock.vendor import a_stock_events as v
        row={"SECURITY_CODE":"600519","NOTICE_DATE":"2024-06-01","REPORT_DATE":"2024-06-30","PREDICT_FINANCE":"利润","PREDICT_AMT_LOWER":100}
        with patch.object(v,"_em_datacenter_strict",return_value=[row]) as call:
            r=corporate("earnings-forecast","600519.SH",date(2024,1,1),date(2024,6,28))
            self.assertEqual(r["rows"][0]["amount_lower"],100)
            self.assertIsNone(r["rows"][0]["amount_upper"])
            self.assertFalse(r["pit_is_exact"])
            self.assertIn("NOTICE_DATE",call.call_args.args[1])
        with patch.object(v,"_em_datacenter_strict",return_value=[{**row,"NOTICE_DATE":"2024-07-01"}]):
            with self.assertRaises(RuntimeError):corporate("earnings-forecast","600519.SH",date(2024,1,1),date(2024,6,28))
    def test_lockup(self):
        from alphastock.vendor import a_stock_events as v
        row={"SECURITY_CODE":"600519","FREE_DATE":"2024-06-01","FREE_SHARES":12}
        with patch.object(v,"_em_datacenter_strict",return_value=[row]):
            self.assertEqual(corporate("lockup","600519.SH",date(2024,1,1),date(2024,6,28))["rows"],[row])
        with patch.object(v,"_em_datacenter_strict",return_value=[{**row,"SECURITY_CODE":"000001"}]):
            with self.assertRaises(RuntimeError):corporate("lockup","600519.SH",date(2024,1,1),date(2024,6,28))
    def test_repo(self):
        from alphastock.vendor import a_stock_macro as v
        class Response:
            content=b"2024-06-27,,,,,,1.5,1.8,2.0\n2024-06-28,,,,,,1.6,1.9,2.1\n"
        with patch.object(v,"_v39_http",return_value=Response()):
            r=macro("repo-fr",date(2024,6,28),date(2024,6,28))
            self.assertEqual(len(r["rows"]),1)
            self.assertEqual(r["rows"][0]["FR007"],1.9)
